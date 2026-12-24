import sys
from pathlib import Path
import pandas as pd
import os
import csv
from datetime import datetime

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from sqlalchemy import create_engine, text
from utls.config import Config

# 读取 Excel 或 CSV 文件，并返回 DataFrame
def read_excel(
        path: str,
        encoding: str = 'utf-8',
        auto_seq: bool = True,
        seq_col: str = '序号'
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


class SQLOperator:
    def __init__(self):
        try:
            # Config.sqlalchemy_uri() 需返回 postgresql+psycopg://user:pass@host:port/db
            self.engine = create_engine(
                Config.sqlalchemy_uri(),
                pool_pre_ping=True,
                isolation_level="AUTOCOMMIT",  # 等价于原来 pymysql 的 autocommit=True
            )
        except Exception as e:
            raise Exception(f"数据库连接失败，错误信息: {e}")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.engine.dispose()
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

    def save_from_excel(
            self,
            path: str,
            table_name: str,
            do_backup: bool = False
        ):
        df = read_excel(path)
        df.columns = df.columns.astype(str)

        if do_backup and self._table_exists(table_name):
            self.backup2csv(table_name)

        try:
            df.to_sql(name=table_name, con=self.engine, if_exists='replace', index=False)
            print(f"数据已成功保存到 PostgreSQL 表 '{table_name}' 中。")
        except Exception as e:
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

        print(f"表 '{table_name}' 已备份到 '{csv_path}'。")


if __name__ == "__main__":
    file_path = PROJECT_ROOT / 'doc' / 'qa.csv'
    with PostgresOperator() as pg_operator:
        pg_operator.save_from_excel(path=str(file_path), table_name='qa', do_backup=False)