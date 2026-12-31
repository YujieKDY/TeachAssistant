"""执行 .sql 脚本（建表 / 初始化 schema 等）。

用法：
    from utls.database.schema import execute_sql_file

    execute_sql_file(PROJECT_ROOT / "scripts" / "create_sql.sql")
"""

from pathlib import Path

from sqlalchemy import text

from utls.database.depends import sync_engine
from utls.logger import get_project_logger

logger = get_project_logger(__name__)


def execute_sql_file(sql_file: str | Path, engine=None) -> None:
    """执行 .sql 文件。

    注意：整个文件会作为一次请求发给 PostgreSQL，多条语句会被包在一个隐式事务里执行，
    因此 CREATE DATABASE 之类的语句不能放进来（需拆成单条单独执行）。
    """
    path = Path(sql_file)
    if not path.exists():
        raise FileNotFoundError(f"SQL 文件不存在: {path}")

    sql = path.read_text(encoding="utf-8")
    target_engine = engine if engine is not None else sync_engine
    try:
        with target_engine.connect() as conn:
            conn.execute(text(sql))
        logger.info("SQL 文件执行成功: %s", path)
    except Exception as e:
        logger.error("执行 SQL 文件失败: %s", path, exc_info=True)
        raise Exception(f"执行 SQL 文件失败，错误信息: {e}") from e
