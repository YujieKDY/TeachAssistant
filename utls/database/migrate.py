import sys
from pathlib import Path
from depends import read_excel
import os
import csv
from datetime import datetime

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from sqlalchemy import text

from utls.config import Config
from utls.database.depends import sync_engine as default_engine
from utls.logger import get_project_logger

logger = get_project_logger(__name__)



class TableCoverter:
    def __init__(self, engine=None):
        # 复用 depends.py 里的共享同步引擎
        self.engine = engine if engine is not None else default_engine
        # self._owns_engine = engine is not None   # 外部传进来的引擎由外部负责

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        # 共享引擎不在这里 dispose，否则会影响其它使用者
        # if self._owns_engine:
        #       self.engine.dispose()
        return False

    def _table_exists(self, table_name: str) -> bool:
        """判断当前 schema 下是否存在指定表。"""
        with self.engine.connect() as conn:
            row = conn.execute(
                text(
                    "SELECT 1 FROM information_schema.tables "
                    "WHERE table_schema = current_schema() AND table_name = :t"
                ),
                {"t": table_name},
            ).first()
        return row is not None

    def excel2table(
            self,
            path: str,
            rename: bool = False,
            table_name: str = None,
            do_backup: bool = False
        ):
        df = read_excel(path)
        df.columns = df.columns.astype(str)

        # 默认表名为 Excel 文件名（不含扩展名），若 rename 为 True，则使用传入的 table_name 覆盖。
        if not rename:
            table_name = os.path.splitext(os.path.basename(path))[0]

        if do_backup and self._table_exists(table_name):
            self.backup2csv(table_name)

        try:
            df.to_sql(name=table_name, con=self.engine, if_exists='replace', index=False)
            logger.info(f"数据已成功保存到 PostgreSQL 表 '{table_name}' 中。")
        except Exception as e:
            logger.error("保存数据到 PostgreSQL 失败", exc_info=True)
            raise Exception(f"保存数据到 PostgreSQL 失败，错误信息: {e}")

    def backup2csv(
            self,
            table_name: str,
            backup_table_name: str | None = None,
            backup_dir: str | os.PathLike | None = None,
            batch_size: int = 1000
        ):
        out_dir = Path(backup_dir) if backup_dir else PROJECT_ROOT / Config.BACKUP_DIR
        out_dir.mkdir(parents=True, exist_ok=True)

        if not backup_table_name:
            backup_table_name = f"{table_name}_{datetime.now():%Y%m%d_%H%M%S}"
        if not str(backup_table_name).lower().endswith('.csv'):
            backup_table_name = f"{backup_table_name}.csv"

        csv_path = out_dir / backup_table_name

        # PG 没有 SSCursor，用 stream_results + yield_per 分批从服务端拉取
        try:
            with self.engine.connect() as conn:
                result = conn.execution_options(stream_results=True).execute(
                    text(f'SELECT * FROM "{table_name}"')
                )
                with open(csv_path, 'w', newline='', encoding='utf-8-sig') as f:
                    writer = csv.writer(f)
                    writer.writerow(list(result.keys()))
                    for rows in result.partitions(batch_size):
                        writer.writerows(rows)
                result.close()
        except Exception as e:
            raise Exception(f"备份表失败，错误信息: {e}")

        logger.info(f"表 '{table_name}' 已备份到 '{csv_path}'。")


if __name__ == "__main__":
    pass

    # 把 Excel/CSV 文件导入 PostgreSQL 表，若表已存在则先备份。
    # file_path = PROJECT_ROOT / 'doc' / 'qa.csv'
    # with TableCoverter() as table_coverter:
    #     table_coverter.excel2table(path=str(file_path), table_name='qa', do_backup=False)

    # 执行 SQL 文件创建表结构（已拆到 schema.py）
    # from utls.database.schema import execute_sql_file
    # execute_sql_file(PROJECT_ROOT / 'scripts' / 'create_sql.sql')