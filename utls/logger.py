"""项目统一日志模块。

用法：
    from utls.logger import get_project_logger

    logger = get_project_logger(__name__)
    logger.info("数据已写入 %s 条", total)
    logger.warning("...")
    logger.error("...", exc_info=True)

默认同时输出到：
  - 控制台（级别取 Config.LOG_LEVEL，默认 INFO）
  - 日志文件 logs/app.log（级别取 Config.LOG_FILE_LEVEL，默认 DEBUG，便于排查）

第三方库（pymilvus / grpc / httpx / sqlalchemy.engine 等）的噪音默认压到 WARNING，
可通过 quiet_loggers 覆盖（值传 None 表示不干预该库）：
    get_logger(__name__, quiet_loggers={"httpx": "ERROR", "sqlalchemy.engine": None})
"""

import logging
import sys
from pathlib import Path

from utls.config import Config

PROJECT_ROOT = Path(__file__).resolve().parents[1]

LOG_FORMAT = "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

# 第三方库噪音默认压到 WARNING；None 表示不干预该库级别
DEFAULT_QUIET_LOGGERS: dict[str, int | str | None] = {
    "pymilvus": logging.WARNING,
    "grpc": logging.WARNING,
    "urllib3": logging.WARNING,
    "httpx": logging.WARNING,
    "httpcore": logging.WARNING,
    "sqlalchemy.engine": logging.WARNING,
    "transformers": logging.WARNING,
    "sentence_transformers": logging.WARNING,
    "modelscope": logging.WARNING,
    "asyncio": logging.WARNING,
}

# 标记本项目添加的 handler，避免重复调用时重复注册
_HANDLER_MARK = "_teaching_assistant_handler"
_configured = False


def _to_level(level: int | str) -> int:
    """把 "INFO" / logging.INFO 统一成 int。"""
    if isinstance(level, str):
        return logging.getLevelNamesMapping()[level.upper()]
    return level


def setup_logging(
        level: int | str | None = None,
        log_file: str | Path | None = None,
        file_level: int | str | None = None,
        quiet_loggers: dict[str, int | str | None] | None = None,
    ) -> None:
    """配置全局日志（幂等：重复调用不会重复添加 handler）。

    :param level: 控制台级别；None 取 Config.LOG_LEVEL
    :param log_file: 日志文件路径；None 取 PROJECT_ROOT / Config.LOG_FILE
    :param file_level: 文件级别；None 取 Config.LOG_FILE_LEVEL
    :param quiet_loggers: 第三方库噪音级别覆盖，如 {"pymilvus": "ERROR"}
    """
    global _configured

    # 第三方库噪音过滤：每次调用都生效，方便临时调大/关闭某个库
    noisy = dict(DEFAULT_QUIET_LOGGERS)
    if quiet_loggers:
        noisy.update(quiet_loggers)
    for lib, lvl in noisy.items():
        if lvl is not None:
            logging.getLogger(lib).setLevel(_to_level(lvl))

    if _configured:
        return

    console_level = _to_level(level if level is not None else Config.LOG_LEVEL)
    file_level = _to_level(file_level if file_level is not None else Config.LOG_FILE_LEVEL)
    path = Path(log_file) if log_file is not None else PROJECT_ROOT / Config.LOG_FILE

    root = logging.getLogger()
    # 根级别取两者更低者，否则低于控制台级别的记录到不了文件 handler
    root.setLevel(min(console_level, file_level))

    formatter = logging.Formatter(LOG_FORMAT, datefmt=DATE_FORMAT)

    # 控制台输出
    console = logging.StreamHandler(sys.stdout)
    console.setLevel(console_level)
    console.setFormatter(formatter)
    setattr(console, _HANDLER_MARK, True)
    root.addHandler(console)

    # 文件输出
    path.parent.mkdir(parents=True, exist_ok=True)
    file_handler = logging.FileHandler(path, encoding="utf-8")
    file_handler.setLevel(file_level)
    file_handler.setFormatter(formatter)
    setattr(file_handler, _HANDLER_MARK, True)
    root.addHandler(file_handler)

    _configured = True


def get_project_logger(
        name: str | None = None,
        level: int | str | None = None,
        log_file: str | Path | None = None,
        file_level: int | str | None = None,
        quiet_loggers: dict[str, int | str | None] | None = None,
    ) -> logging.Logger:
    """获取项目统一日志器。

    :param name: 日志器名称，推荐传 __name__，便于定位输出来源
    :param level: 当前模块日志器的级别（只影响本模块，如 "DEBUG"）
    :param log_file: 首次配置时使用的日志文件路径
    :param file_level: 首次配置时写入文件的级别
    :param quiet_loggers: 第三方库噪音级别覆盖
    """
    setup_logging(log_file=log_file, file_level=file_level, quiet_loggers=quiet_loggers)
    logger = logging.getLogger(name or "teaching_assistant")
    if level is not None:
        logger.setLevel(_to_level(level))
    return logger
