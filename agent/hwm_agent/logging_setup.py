"""日志初始化。

要求：``%ProgramData%\\HostMonitor\\logs\\agent.log``，RotatingFileHandler 1MB × 3，中文日志。
打包为 ``--windowed`` 后没有控制台，因此日志是唯一可观测渠道，必须保证可用：
数据目录不可写时退到临时目录；仍失败则只输出到 stderr，不让程序因日志崩溃。
"""

from __future__ import annotations

import logging
import logging.handlers
import os
import sys
import tempfile
from pathlib import Path

from . import LOG_BACKUP_COUNT, LOG_FILE_NAME, LOG_MAX_BYTES
from . import config

LOGGER_NAME = "hwm_agent"
_FORMAT = "%(asctime)s %(levelname)-7s [%(name)s] %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

_configured = False


def _fallback_log_path() -> Path:
    directory = Path(tempfile.gettempdir()) / "HostMonitor" / "logs"
    directory.mkdir(parents=True, exist_ok=True)
    return directory / LOG_FILE_NAME


def log_file() -> Path:
    """当前使用的日志文件路径（供「查看日志」菜单使用）。"""
    try:
        path = config.logs_dir() / LOG_FILE_NAME
    except OSError:
        path = _fallback_log_path()
    return path


def setup_logging(console: bool | None = None, level: int = logging.INFO) -> logging.Logger:
    """配置根日志器并返回 ``hwm_agent`` 日志器。重复调用是安全的。"""
    global _configured
    logger = logging.getLogger(LOGGER_NAME)
    if _configured:
        return logger

    if console is None:
        console = sys.stderr is not None

    logger.setLevel(level)
    logger.propagate = False
    formatter = logging.Formatter(_FORMAT, datefmt=_DATE_FORMAT)

    handlers: list[logging.Handler] = []
    try:
        path = log_file()
        file_handler = logging.handlers.RotatingFileHandler(
            str(path),
            maxBytes=LOG_MAX_BYTES,
            backupCount=LOG_BACKUP_COUNT,
            encoding="utf-8",
        )
        file_handler.setFormatter(formatter)
        handlers.append(file_handler)
    except OSError:
        pass

    if console:
        stream_handler = logging.StreamHandler(stream=sys.stderr)
        stream_handler.setFormatter(formatter)
        handlers.append(stream_handler)

    if not handlers:
        logger.addHandler(logging.NullHandler())
    for handler in handlers:
        logger.addHandler(handler)

    _configured = True
    logger.info("日志已初始化（文件：%s）", log_file())
    return logger


def open_log_folder() -> None:
    """在资源管理器中打开日志目录（失败由调用方处理）。"""
    path = log_file()
    try:
        if os.name == "nt":
            os.startfile(str(path))  # type: ignore[attr-defined]
        else:
            import subprocess

            subprocess.Popen(["xdg-open", str(path)])
    except OSError:
        pass
