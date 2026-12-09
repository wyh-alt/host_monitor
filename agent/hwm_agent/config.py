"""本地配置管理。

配置位置：
1. ``%ProgramData%\\HostMonitor\\agent.json``（首选，安装包会预先创建并授权）
2. 若该目录不可写，回退到 ``%LOCALAPPDATA%\\HostMonitor\\agent.json``

写入方式为「临时文件 + 原子替换」，避免断电/崩溃产生半截 JSON；
写入后尽力把文件 ACL 限制为当前用户（失败只记日志，不影响主流程）。
"""

from __future__ import annotations

import getpass
import json
import logging
import os
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from . import DEFAULT_REPORT_INTERVAL, DEFAULT_SERVER_URL

APP_DIR_NAME = "HostMonitor"
CONFIG_FILE_NAME = "agent.json"
LOG_DIR_NAME = "logs"
BOOTSTRAP_REG_KEY = r"Software\HostMonitor"

_log = logging.getLogger(__name__)


# --------------------------------------------------------------------------- #
# 路径解析
# --------------------------------------------------------------------------- #
def _system_drive_dir() -> Path:
    program_data = os.environ.get("ProgramData") or r"C:\ProgramData"
    return Path(program_data) / APP_DIR_NAME


def _user_dir() -> Path:
    local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(local) / APP_DIR_NAME


def _is_writable(directory: Path) -> bool:
    """真正尝试写一个临时文件，避免仅凭 os.access 误判（Windows ACL 下不可靠）。"""
    probe: Path | None = None
    try:
        directory.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix=".write-test-", dir=str(directory))
        probe = Path(name)
        os.close(fd)
        return True
    except OSError:
        return False
    finally:
        if probe is not None:
            try:
                probe.unlink()
            except OSError:
                pass


def resolve_data_dir() -> Path:
    """返回可写的数据目录；两个候选都不可写时退回用户目录（调用方负责记日志）。"""
    candidates = [_system_drive_dir(), _user_dir()]
    for directory in candidates:
        if _is_writable(directory):
            return directory
    # 理论上不会走到这里：再建一次用户目录，失败就抛给调用方
    fallback = _user_dir()
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback


_CACHED_DATA_DIR: Path | None = None


def data_dir() -> Path:
    global _CACHED_DATA_DIR
    if _CACHED_DATA_DIR is None:
        _CACHED_DATA_DIR = resolve_data_dir()
    return _CACHED_DATA_DIR


def logs_dir() -> Path:
    directory = data_dir() / LOG_DIR_NAME
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def log_file_path() -> Path:
    return logs_dir() / "agent.log"


def config_path() -> Path:
    return data_dir() / CONFIG_FILE_NAME


# --------------------------------------------------------------------------- #
# 安装包写入的引导参数（HKLM\Software\HostMonitor）
# --------------------------------------------------------------------------- #
def read_bootstrap() -> dict[str, str]:
    """读取安装包静默部署参数（ServerUrl / EnrollmentKey），不存在则返回空 dict。"""
    result: dict[str, str] = {}
    if os.name != "nt":
        return result
    try:
        import winreg
    except ImportError:  # pragma: no cover - 非 Windows
        return result

    for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            with winreg.OpenKey(root, BOOTSTRAP_REG_KEY) as key:
                for value_name, field_name in (("ServerUrl", "server_url"), ("EnrollmentKey", "enrollment_key")):
                    if field_name in result:
                        continue
                    try:
                        value, _ = winreg.QueryValueEx(key, value_name)
                    except OSError:
                        continue
                    if isinstance(value, str) and value.strip():
                        result[field_name] = value.strip()
        except OSError:
            continue
    return result


# --------------------------------------------------------------------------- #
# 配置文件 ACL（尽力而为）
# --------------------------------------------------------------------------- #
def _current_account() -> str:
    """返回 ``域\\用户`` 形式的账户名；icacls 需要可解析的名称。"""
    domain = os.environ.get("USERDOMAIN", "").strip()
    user = os.environ.get("USERNAME", "").strip() or getpass.getuser()
    if domain and user:
        return f"{domain}\\{user}"
    return user


def _run_icacls(args: list[str]) -> None:
    completed = subprocess.run(
        ["icacls", *args],
        capture_output=True,
        timeout=15,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    output = (completed.stdout or b"") + (completed.stderr or b"")
    try:
        text = output.decode("mbcs", errors="replace")
    except LookupError:  # pragma: no cover - 非中文 Windows
        text = output.decode("utf-8", errors="replace")
    if completed.returncode != 0 or "Failed processing" in text:
        raise OSError(text.strip() or f"icacls 退出码 {completed.returncode}")


def _restrict_permissions(path: Path) -> None:
    """把配置文件 ACL 限制为「当前用户 + SYSTEM + Administrators」。

    注意顺序：先 ``/reset`` + ``/grant``（此时仍继承目录权限，不会把自己锁在外面），
    确认可读后再 ``/inheritance:r`` 去掉继承。任何一步失败都回滚为继承权限，
    绝不能让配置文件变成不可读——否则下次启动会丢失登记信息。
    """
    if os.name != "nt":
        try:
            path.chmod(0o600)
        except OSError:
            pass
        return

    account = _current_account()
    try:
        _run_icacls([str(path), "/reset"])
        _run_icacls([str(path), "/grant:r", f"{account}:(F)", "*S-1-5-18:(F)", "*S-1-5-32-544:(F)"])
        # 自检：确认本进程仍能读取，再移除继承
        with path.open("rb"):
            pass
        _run_icacls([str(path), "/inheritance:r"])
    except OSError as exc:  # 权限限制失败不影响功能，但要保证文件可读
        _log.warning("限制配置文件权限失败，回滚为继承权限：%s", exc)
        try:
            _run_icacls([str(path), "/inheritance:e"])
            _run_icacls([str(path), "/grant:r", f"{account}:(F)"])
        except OSError:
            pass


# --------------------------------------------------------------------------- #
# 配置数据模型
# --------------------------------------------------------------------------- #
@dataclass
class AgentConfig:
    """被控端本地配置，字段与需求一一对应。"""

    server_url: str = ""
    agent_id: str = ""
    agent_token: str = ""
    display_name: str = ""
    group: str = ""
    owner: str = ""
    note: str = ""
    report_interval: int = DEFAULT_REPORT_INTERVAL
    collect_processes: bool = True
    autostart: bool = True
    enrolled_at: int | None = None

    # -- 派生属性 -----------------------------------------------------------
    @property
    def is_enrolled(self) -> bool:
        return bool(self.agent_id and self.agent_token and self.server_url)

    @property
    def base_url(self) -> str:
        return normalize_server_url(self.server_url)

    @property
    def effective_interval(self) -> int:
        return clamp_interval(self.report_interval)

    def masked_token(self) -> str:
        token = self.agent_token or ""
        if len(token) <= 8:
            return "*" * len(token)
        return f"{token[:4]}…{token[-4:]}"

    def summary_lines(self) -> list[tuple[str, str]]:
        """登记窗口只读摘要使用的字段列表。"""
        enrolled = ""
        if self.enrolled_at:
            enrolled = time.strftime("%Y-%m-%d %H:%M", time.localtime(self.enrolled_at))
        return [
            ("显示名称", self.display_name or "—"),
            ("服务端地址", self.server_url or "—"),
            ("分组", self.group or "—"),
            ("负责人", self.owner or "—"),
            ("备注", self.note or "—"),
            ("主机 ID", (self.agent_id[:12] + "…") if len(self.agent_id) > 12 else (self.agent_id or "—")),
            ("登记时间", enrolled or "—"),
        ]

    # -- 序列化 -------------------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["server_url"] = self.base_url if data.get("server_url") else ""
        return data

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "AgentConfig":
        def text(key: str) -> str:
            value = raw.get(key, "")
            return value.strip() if isinstance(value, str) else ""

        report_interval = raw.get("report_interval", DEFAULT_REPORT_INTERVAL)
        try:
            report_interval = clamp_interval(int(report_interval))
        except (TypeError, ValueError):
            report_interval = DEFAULT_REPORT_INTERVAL

        collect_processes = raw.get("collect_processes", True)
        autostart = raw.get("autostart", True)
        enrolled_at = raw.get("enrolled_at")
        try:
            enrolled_at = int(enrolled_at) if enrolled_at is not None else None
        except (TypeError, ValueError):
            enrolled_at = None

        return cls(
            server_url=text("server_url"),
            agent_id=text("agent_id"),
            agent_token=text("agent_token"),
            display_name=text("display_name"),
            group=text("group"),
            owner=text("owner"),
            note=text("note"),
            report_interval=report_interval,
            collect_processes=bool(collect_processes),
            autostart=bool(autostart),
            enrolled_at=enrolled_at,
        )

    # -- 读写 ---------------------------------------------------------------
    def save(self, path: Path | None = None) -> Path:
        target = Path(path) if path else config_path()
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self.to_dict(), ensure_ascii=False, indent=2)

        # 同目录临时文件 + os.replace，保证原子性
        fd, tmp_name = tempfile.mkstemp(prefix=".agent-", suffix=".tmp", dir=str(target.parent))
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_path, target)
        except BaseException:
            try:
                tmp_path.unlink()
            except OSError:
                pass
            raise

        _restrict_permissions(target)
        _log.info("配置已保存：%s", target)
        return target

    @classmethod
    def load(cls, path: Path | None = None) -> "AgentConfig | None":
        target = Path(path) if path else config_path()
        try:
            with target.open("r", encoding="utf-8") as handle:
                raw = json.load(handle)
        except FileNotFoundError:
            return None
        except (OSError, json.JSONDecodeError) as exc:
            _log.warning("读取配置失败（%s）：%s，将按未登记处理", target, exc)
            return None
        if not isinstance(raw, dict):
            _log.warning("配置文件格式异常：%s", target)
            return None
        return cls.from_dict(raw)


def clamp_interval(value: int, low: int = 2, high: int = 300) -> int:
    """把上报间隔限制在合理区间，避免服务端/配置写坏导致忙循环。"""
    try:
        number = int(value)
    except (TypeError, ValueError):
        return DEFAULT_REPORT_INTERVAL
    return max(low, min(high, number))


def normalize_server_url(url: str) -> str:
    """规范化服务端地址：补协议、去尾部斜杠。"""
    text = (url or "").strip()
    if not text:
        return ""
    if "://" not in text:
        text = "http://" + text
    return text.rstrip("/")


def default_server_url() -> str:
    """未登记时的默认服务端地址：安装参数优先，其次本机默认。"""
    bootstrap = read_bootstrap()
    return normalize_server_url(bootstrap.get("server_url") or DEFAULT_SERVER_URL)


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))
