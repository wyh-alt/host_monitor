"""服务端全局配置与默认参数。"""
from __future__ import annotations

import os
from pathlib import Path

VERSION = "1.0.0"
BUILD = "2026-12-10-light-icon"
PUSH_INTERVAL_SEC = 3  # WebSocket 快照推送节拍（独立于 Agent 上报间隔）
APP_NAME = "Host Monitor"
COOKIE_NAME = "hwm_session"
SESSION_TTL = 12 * 3600

BASE_DIR = Path(__file__).resolve().parent.parent          # server/
PROJECT_DIR = BASE_DIR.parent                               # 仓库根目录
DATA_DIR = Path(os.environ.get("HWM_DATA_DIR", BASE_DIR / "data"))
DB_PATH = Path(os.environ.get("HWM_DB_PATH", DATA_DIR / "monitor.db"))
WEB_DIST = Path(os.environ.get("HWM_WEB_DIST", PROJECT_DIR / "web" / "dist"))
PASSWORD_FILE = DATA_DIR / "admin-password.txt"
API_KEY_FILE = DATA_DIR / "agent-api-key.txt"

HOST = os.environ.get("HWM_HOST", "0.0.0.0")
PORT = int(os.environ.get("HWM_PORT", "8848"))

# 时序采样档位：range -> (窗口秒数, 聚合步长秒数)
RANGE_SPEC: dict[str, tuple[int, int]] = {
    "1h": (3600, 15),
    "6h": (6 * 3600, 60),
    "24h": (24 * 3600, 300),
    "7d": (7 * 24 * 3600, 1800),
}

DEFAULT_SETTINGS: dict = {
    "site_name": "音乐制作部 · 算力资源监控",
    "report_interval_sec": 5,
    "offline_after_sec": 30,
    "sample_interval_sec": 15,
    "retention_days": 14,
    "auto_approve": True,
    "require_enrollment_key": False,
    "enrollment_key": "",
    "cpu_busy_threshold": 70,
    "gpu_busy_threshold": 60,
    "mem_busy_threshold": 85,
    "idle_window_min": 30,
    "agent_api_enabled": True,
    "default_range": "1h",
    "spark_points": 60,
}


def ensure_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
