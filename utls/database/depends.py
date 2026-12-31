from typing import AsyncGenerator
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials  # 解析 Authorization: Bearer 头
from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from jose import JWTError, jwt                       # python-jose：JWT 的编解码库
import pandas as pd
import os

from utls.config import Config
from utls.logger import get_project_logger

logger = get_project_logger(__name__)

# PostgreSQL 异步连接池
engine = create_async_engine(
    Config.sqlalchemy_uri(),
    pool_size=10,
    max_overflow=20,
    echo=False,
)
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)

# PostgreSQL 同步连接池（pandas.to_sql / SQLOperator 等同步代码共用）
sync_engine = create_engine(
    Config.sqlalchemy_uri(),
    pool_pre_ping=True,
    isolation_level="AUTOCOMMIT",
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI 依赖：获取异步数据库会话，自动提交 / 回滚 / 关闭。"""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


# 读取 Excel 或 CSV 文件，并返回 DataFrame
def read_excel(
        path: str,
        encoding: str = 'utf-8',
        auto_seq: bool = True,
        seq_col: str = 'number'
    ) -> pd.DataFrame:
    if not os.path.exists(path):
        raise FileNotFoundError(f"文件不存在: {path}")

    ext = os.path.splitext(path)[1].lower()
    if ext == '.csv':
        try:
            df = pd.read_csv(path, encoding=encoding)
        except UnicodeDecodeError:
            df = pd.read_csv(path, encoding='gbk')
    elif ext in ('.xls', '.xlsx'):
        df = pd.read_excel(path)
    else:
        raise ValueError(f"不支持的文件类型: {ext}")

    df.columns = [str(c).strip().lstrip('\ufeff') for c in df.columns]

    if auto_seq and seq_col not in df.columns:
        df.insert(0, seq_col, range(1, len(df) + 1))

    return df