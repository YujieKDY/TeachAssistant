import os
from urllib.parse import quote_plus


class Config:
    # PostgreSQL 配置
    PG_HOST = 'localhost'
    PG_PORT = 5432
    PG_USER = 'rag'
    PG_PASSWORD = 'rag123456'
    PG_DATABASE = 'rag'
    BACKUP_DIR = 'backup'

    @classmethod
    def sqlalchemy_uri(cls) -> str:
        """SQLAlchemy 连接串（pandas.to_sql 需要 SQLAlchemy 连接，不能传裸驱动）。"""
        return (
            f"postgresql+psycopg2://{quote_plus(cls.PG_USER)}:{quote_plus(cls.PG_PASSWORD)}"
            f"@{cls.PG_HOST}:{cls.PG_PORT}/{cls.PG_DATABASE}"
        )

    # milvus 配置
    MILVUS_HOST = 'localhost'
    MILVUS_PORT = 19530
    MILVUS_TOKEN = ''          # 无鉴权时留空

    @classmethod
    def milvus_uri(cls) -> str:
        """Milvus 连接地址。"""
        return f"http://{cls.MILVUS_HOST}:{cls.MILVUS_PORT}"

    # 模型配置
    BGE_EMBED_MODEL = r'D:\models\bge-m3'
    BGE_RERANK_MODEL = r'C:\Users\yujie\.cache\modelscope\models\BAAI--bge-reranker-v2-m3\snapshots\master'
    DENSE_DIM = 1024

    # LLM 配置（原先写在 .env 里）
    MODEL_NAME = 'deepseek-chat'
    MODEL_BASE_URL = 'https://api.deepseek.com/v1'
    MODEL_API_KEY = 'sk-618126da7fb64be9b9296286ea64f462'


# pymilvus 在 import 时会执行 load_dotenv() 并按环境变量 MILVUS_URI 建立默认连接，
# 若环境/残留文件里是该值以外的非法 URI，import 阶段就会抛 ConnectionConfigException。
# 这里统一以 config.py 为准覆盖，保证配置只有这一个来源。
os.environ['MILVUS_URI'] = Config.milvus_uri()
os.environ['MILVUS_TOKEN'] = Config.MILVUS_TOKEN
os.environ['MODEL_NAME'] = Config.MODEL_NAME
os.environ['MODEL_BASE_URL'] = Config.MODEL_BASE_URL
os.environ['MODEL_API_KEY'] = Config.MODEL_API_KEY