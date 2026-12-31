import os
from urllib.parse import quote_plus


class Config:
    # PostgreSQL 配置
    PG_HOST = 'localhost'
    PG_PORT = 5432
    PG_USER = 'teach_assistant'
    PG_PASSWORD = 'root123456'
    PG_DATABASE = 'teach_assistant'
    BACKUP_DIR = 'backup'

    # 日志配置
    LOG_LEVEL = 'INFO'            # 控制台日志级别
    LOG_FILE = 'logs/app.log'     # 日志文件路径（相对项目根目录）
    LOG_FILE_LEVEL = 'DEBUG'      # 写入日志文件的级别（比控制台更详细，便于排查）

    @classmethod
    def sqlalchemy_uri(cls) -> str:
        """同步引擎连接串（psycopg3 驱动；pandas.to_sql 必须用同步引擎）。"""
        return (
            f"postgresql+psycopg://{quote_plus(cls.PG_USER)}:{quote_plus(cls.PG_PASSWORD)}"
            f"@{cls.PG_HOST}:{cls.PG_PORT}/{cls.PG_DATABASE}"
        )

    # milvus 配置
    MILVUS_HOST = 'localhost'
    MILVUS_PORT = 19530
    MILVUS_TOKEN = ''       # 无鉴权时留空
    TEXT_MAX_LENGTH = 8192  # Milvus VARCHAR 的最大长度（按 UTF-8 字节数计算）

    @classmethod
    def milvus_uri(cls) -> str:
        """Milvus 连接地址。"""
        return f"http://{cls.MILVUS_HOST}:{cls.MILVUS_PORT}"

    # 模型配置
    BGE_EMBED_MODEL = r'D:\models\bge-m3'
    BGE_RERANK_MODEL = r'C:\Users\yujie\.cache\modelscope\models\BAAI--bge-reranker-v2-m3\snapshots\master'
    DENSE_DIM = 1024

    # LLM 配置（开发完成后在 .env 里）
    MODEL_NAME = 'deepseek-chat'
    MODEL_BASE_URL = 'https://api.deepseek.com/v1'
    MODEL_API_KEY = 'sk-618126da7fb64be9b9296286ea64f462'

    # JWT 配置
    jwt_secret_key = 'your-secret-key'
    jwt_algorithm = 'HS256'
    default_tenant_id = None    # Token 里没带 tenant_id 时的默认值


# pymilvus 在 import 时会执行 load_dotenv() 并按环境变量 MILVUS_URI 建立默认连接，
# 若环境/残留文件里是该值以外的非法 URI，import 阶段就会抛 ConnectionConfigException。
# 这里统一以 config.py 为准覆盖，保证配置只有这一个来源。
os.environ['MILVUS_URI'] = Config.milvus_uri()
os.environ['MILVUS_TOKEN'] = Config.MILVUS_TOKEN
os.environ['MODEL_NAME'] = Config.MODEL_NAME
os.environ['MODEL_BASE_URL'] = Config.MODEL_BASE_URL
os.environ['MODEL_API_KEY'] = Config.MODEL_API_KEY