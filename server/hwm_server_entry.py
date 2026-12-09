"""Host Monitor 服务端可执行入口（PyInstaller 打包用）。

开发模式：python hwm_server_entry.py
打包后：hwm-server.exe，数据目录固定为 %ProgramData%\\HostMonitorServer\\data
"""
from __future__ import annotations

import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path


def resource_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS"))
    return Path(__file__).resolve().parent


def resolve_data_dir() -> Path:
    if not getattr(sys, "frozen", False):
        return Path(__file__).resolve().parent / "data"
    base = Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData"))
    preferred = Path(os.environ.get("HWM_DATA_DIR", base / "HostMonitorServer" / "data"))
    try:
        preferred.mkdir(parents=True, exist_ok=True)
        probe = preferred / ".write-test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return preferred
    except OSError:
        fallback = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "HostMonitorServer" / "data"
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback


def main() -> None:
    root = resource_dir()
    web = root / "web" / "dist"
    if web.exists():
        os.environ.setdefault("HWM_WEB_DIST", str(web))

    data = resolve_data_dir()
    os.environ["HWM_DATA_DIR"] = str(data)

    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")

    log_format = logging.Formatter("%(asctime)s %(levelname)-7s %(name)s | %(message)s", "%Y-%m-%d %H:%M:%S")
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)
    for handler in list(root_logger.handlers):
        root_logger.removeHandler(handler)
    file_handler = RotatingFileHandler(
        data / "server.log", maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8"
    )
    file_handler.setFormatter(log_format)
    root_logger.addHandler(file_handler)
    if sys.stdout.isatty():
        console = logging.StreamHandler()
        console.setFormatter(log_format)
        root_logger.addHandler(console)

    import uvicorn

    from app.main import app

    host = os.environ.get("HWM_HOST", "0.0.0.0")
    port = int(os.environ.get("HWM_PORT", "8848"))
    logging.getLogger("hwm").info("Host Monitor 启动：http://%s:%s  数据目录 %s", host, port, data)
    uvicorn.run(app, host=host, port=port, log_level="info", access_log=False, log_config=None)


if __name__ == "__main__":
    main()
