import sys
from pathlib import Path

# 直接运行本文件时，把项目根目录加入 sys.path，保证能导入 utls 包
PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from utls.config import Config   # 必须先导入：配置统一由 config.py 提供，并覆盖 pymilvus 读取的环境变量
from utls.logger import get_project_logger
from pymilvus import DataType, MilvusClient
from utls.database.depends import read_excel

logger = get_project_logger(__name__)

def _truncate_utf8(text: str, max_bytes: int = Config.TEXT_MAX_LENGTH) -> str:
    """按 UTF-8 字节数截断，避免把多字节字符截半。"""
    raw = text.encode("utf-8")
    if len(raw) <= max_bytes:
        return text
    return raw[:max_bytes].decode("utf-8", "ignore")


class MilvusOperator:
    def __init__(self, uri: str | None = None, token: str | None = None):
        try:
            self.client = MilvusClient(uri=uri or Config.milvus_uri(), token=token)
        except Exception as e:
            raise Exception(f"Milvus 连接失败，错误信息: {e}")

        self.embedding_function: object | None = None  # 用于向量化的模型实例，None 表示未加载
        self.rerank_function: object | None = None  # 用于重排序的模型实例，None 表示未加载

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.client.close()
        return False  # 不吞异常，异常继续向上抛

    def load_models(
            self,
            embedding_model_path: str | None = None,    # None 表示用 Config 默认值；传 '' 表示不加载
            rerank_model_path: str | None = None,       # None 表示用 Config 默认值；传 '' 表示不加载
            device: str = 'cpu'                         # bge-m3 / reranker 有 GPU 时传 'cuda'
        ):
        # 默认值在函数内取 Config：避免 def 时就把 Config 快照固定下来
        embedding_model_path = Config.BGE_EMBED_MODEL if embedding_model_path is None else embedding_model_path
        rerank_model_path = Config.BGE_RERANK_MODEL if rerank_model_path is None else rerank_model_path

        # pymilvus 3.x 的 model 模块没有 load()，要实例化具体的 Function 类
        loaded = []
        if embedding_model_path:
            from pymilvus.model.hybrid import BGEM3EmbeddingFunction
            self.embedding_function = BGEM3EmbeddingFunction(
                model_name=embedding_model_path,
                device=device,
            )
            loaded.append(f"embedding={embedding_model_path}")

        if rerank_model_path:
            from sentence_transformers import CrossEncoder
            self.rerank_function = CrossEncoder(
                model_name_or_path=rerank_model_path,
                device=device,
            )
            loaded.append(f"rerank={rerank_model_path}")

        if loaded:
            logger.info("已加载模型: %s", ", ".join(loaded))
        else:
            logger.info("未指定模型路径，未加载任何模型。")

    def save_column_from_excel(
            self,
            path: str,
            collection_name: str,
            embedding_column,           # 列名（str）或列位置（int）
            do_backup: bool = False,
            batch_size: int = 64,       # 编码 + 入库的分批大小
            device: str = 'cpu',        # 有 GPU 时传 'cuda'
        ):
        '''将文件中的一列文本向量化（dense + sparse）后写入 Milvus 集合。'''
        df = read_excel(path)

        # 支持传列名或列位置
        column = df.iloc[:, embedding_column] if isinstance(embedding_column, int) else df[embedding_column]
        texts = column.dropna().astype(str).tolist()
        if not texts:
            raise ValueError(f"列 {embedding_column!r} 没有可用文本")

        if self.client.has_collection(collection_name):
            if do_backup:
                self.backup_collection(collection_name)
            self.client.drop_collection(collection_name)

        # 建表：id 自增主键 + text 原文 + dense/sparse 两路向量
        schema = self.client.create_schema(auto_id=True, enable_dynamic_field=True)
        # 注意参数名是 field_name / datatype（不是 name / dtype）
        schema.add_field(field_name="id", datatype=DataType.INT64, is_primary=True)
        schema.add_field(field_name="text", datatype=DataType.VARCHAR, max_length=Config.TEXT_MAX_LENGTH)
        schema.add_field(field_name="dense", datatype=DataType.FLOAT_VECTOR, dim=Config.DENSE_DIM)
        schema.add_field(field_name="sparse", datatype=DataType.SPARSE_FLOAT_VECTOR)

        index_params = self.client.prepare_index_params()
        # 为稠密向量字段添加 IVF_FLAT 索引，度量类型为内积 (IP)
        index_params.add_index(
            field_name="dense",
            index_name="dense_index",
            index_type="IVF_FLAT",
            metric_type="IP",
            params={"nlist": 128}
        )
        # 为稀疏向量字段添加 SPARSE_INVERTED_INDEX 索引，度量类型为内积 (IP)
        index_params.add_index(
            field_name="sparse",
            index_name="sparse_index",
            index_type="SPARSE_INVERTED_INDEX",
            metric_type="IP",
            params={"drop_ratio_build": 0.2}        # 构建索引时,丢弃20%的低权重值(减少存储,噪声, 精度影响较小)
        )

        # index_params 必须一起传：只传 schema 不会建索引，后续 query/search 会报 collection not loaded
        self.client.create_collection(
            collection_name=collection_name,
            schema=schema,
            index_params=index_params,
        )
        self.client.load_collection(collection_name)

        # 向量化：BGEM3 一次调用同时返回 dense 和 sparse
        if self.embedding_function is None:
            self.load_models(embedding_model_path=Config.BGE_EMBED_MODEL, rerank_model_path='', device=device)

        total = 0
        for start in range(0, len(texts), batch_size):
            batch = texts[start:start + batch_size]
            embeddings = self.embedding_function.encode_documents(batch)
            dense_vectors = embeddings["dense"]     # list[np.ndarray] -> (n, 1024)
            sparse_matrix = embeddings["sparse"].tocsr()   # scipy 稀疏矩阵 -> (n, vocab)

            rows = []
            for offset, (text, dense) in enumerate(zip(batch, dense_vectors)):
                lo, hi = sparse_matrix.indptr[offset], sparse_matrix.indptr[offset + 1]
                rows.append({
                    "text": _truncate_utf8(text),
                    "dense": dense.tolist(),
                    # Milvus 稀疏字段接受 {词表下标: 权重} 的 dict
                    "sparse": {
                        int(i): float(v)
                        for i, v in zip(sparse_matrix.indices[lo:hi], sparse_matrix.data[lo:hi])
                    },
                })

            self.client.insert(collection_name=collection_name, data=rows)
            total += len(rows)
            logger.info("已写入 %s/%s 条", total, len(texts))

        self.client.flush(collection_name)
        logger.info("共写入集合 '%s' %s 条数据。", collection_name, total)


    def save_from_sql(self, sql_operator, table_name: str, do_backup: bool = False):
        # 这里实现从 MySQL 保存数据到 Milvus 的逻辑
        pass

    def backup_collection(self, collection_name: str, backup_dir: str = Config.BACKUP_DIR):
        # 这里实现 Milvus 集合备份的逻辑
        pass

    def search(
            self,
            collection_name: str,
            query_text: str,
            top_k: int = 5,
            candidate_k: int = 20,          # 每路召回多少条候选（融合前）
            ranker: str = 'rrf',            # 'rrf' 或 'weighted'
            weights: tuple[float, float] = (0.7, 0.3),   # weighted 模式下 (dense, sparse) 权重
            rerank: bool = False,           # 是否用 CrossEncoder 做二次重排
            output_fields: list[str] | None = None,
            device: str = 'cpu',
        ) -> list[dict]:
        '''混合检索：dense + sparse 双路召回 → 融合排序（可选再 rerank）。'''
        from pymilvus import AnnSearchRequest, RRFRanker, WeightedRanker

        if not query_text:
            raise ValueError("query_text 不能为空")

        # 模型：query 用 encode_queries（只有它和 encode_documents 是公开入口）
        if self.embedding_function is None:
            self.load_models(
                embedding_model_path=Config.BGE_EMBED_MODEL,
                rerank_model_path=Config.BGE_RERANK_MODEL if rerank else '',
                device=device,
            )
        elif rerank and self.rerank_function is None:
            self.load_models(embedding_model_path='', rerank_model_path=Config.BGE_RERANK_MODEL, device=device)

        # 1) query 向量化：一次得到 dense(1024) + sparse(词表下标->权重)
        query_embeddings = self.embedding_function.encode_queries([query_text])
        dense_query_vector = query_embeddings["dense"][0].tolist()
        sparse_row = query_embeddings["sparse"].tocsr()
        lo, hi = sparse_row.indptr[0], sparse_row.indptr[1]
        sparse_query_vector = {
            int(i): float(v) for i, v in zip(sparse_row.indices[lo:hi], sparse_row.data[lo:hi])
        }

        # 2) 两路召回请求：字段名和索引 metric 要与建表时一致（都是 IP）
        reqs = [
            AnnSearchRequest(
                data=[dense_query_vector],
                anns_field="dense",
                param={"metric_type": "IP"},
                limit=candidate_k,
            ),
            AnnSearchRequest(
                data=[sparse_query_vector],
                anns_field="sparse",
                param={"metric_type": "IP"},
                limit=candidate_k,
            ),
        ]

        # 3) 融合：RRF 只看排名不看分数（更稳）；WeightedRanker 需要分数可比
        if ranker == 'rrf':
            fusion_ranker = RRFRanker(60)
        elif ranker == 'weighted':
            fusion_ranker = WeightedRanker(*weights)
        else:
            raise ValueError("ranker 只能是 'rrf' 或 'weighted'")

        hits = self.client.hybrid_search(
            collection_name=collection_name,
            reqs=reqs,
            ranker=fusion_ranker,
            limit=top_k if not rerank else max(top_k * 4, top_k),
            output_fields=output_fields or ["text"],
        )[0]   # 一次只查一个 query，取第 0 组结果

        results = [
            {
                "id": hit.get("id"),
                "score": hit.get("distance"),
                "text": (hit.get("entity") or {}).get("text"),
            }
            for hit in hits
        ]

        # 4) 可选：CrossEncoder 精排（对 query-文档 打分，比向量相似度更准）
        if rerank and results:
            pairs = [[query_text, r["text"] or ""] for r in results]
            scores = self.rerank_function.predict(pairs)
            for r, s in zip(results, scores):
                r["rerank_score"] = float(s)
            results.sort(key=lambda r: r["rerank_score"], reverse=True)
            results = results[:top_k]

        return results



if __name__ == "__main__":
    # 测试：建集合 + 把 doc/qa.csv 的「问题」列向量化（dense + sparse）后写入 Milvus
    file_path = PROJECT_ROOT / 'doc' / 'qa.csv'
    collection = 'qa_hybrid'

    with MilvusOperator() as milvus_operator:
        logger.info("已连接 %s", Config.milvus_uri())

        milvus_operator.save_column_from_excel(
            path=str(file_path),
            collection_name=collection,
            embedding_column='问题',
            do_backup=False,
            batch_size=64,
            device='cuda',              # 没有 GPU 就改成 'cpu'
        )

        logger.info("现有集合: %s", milvus_operator.client.list_collections())
        logger.info("集合条数: %s", milvus_operator.client.query(
            collection, filter='', output_fields=['count(*)'], consistency_level='Strong'))
        logger.info("前 3 条: %s", milvus_operator.client.query(
            collection, filter='', limit=3, output_fields=['id', 'text']))

        # 混合检索并打印结果
        query = "中考没有必要重视"
        results = milvus_operator.search(
            collection_name=collection,
            query_text=query,
            top_k=5,
            candidate_k=20,
            ranker='rrf',
            rerank=True,
            output_fields=['text'],
            device='cuda',
        )

        logger.info("\n查询: %s  (共 %s 条)", query, len(results))
        for i, r in enumerate(results, 1):
            line = f"  {i}. id={r['id']} score={r['score']:.4f}"
            if 'rerank_score' in r:
                line += f" rerank={r['rerank_score']:.4f}"
            logger.info(line)
            logger.info("     %s", r['text'])
        