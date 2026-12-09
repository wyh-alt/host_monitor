"""Windows 平台相关的小工具：DPI 感知、单实例互斥体、实例间通知、开机自启。

全部函数在异常时返回安全默认值，保证非 Windows / 权限受限环境下不崩溃。
"""

from __future__ import annotations

import ctypes
import logging
import os
import sys
import threading
from ctypes import wintypes
from pathlib import Path

from . import LOCAL_MUTEX_NAME, MUTEX_NAME, PIPE_NAME

_log = logging.getLogger(__name__)

ERROR_ALREADY_EXISTS = 183
ERROR_ACCESS_DENIED = 5

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE_NAME = "HostMonitorAgent"

_dpi_configured = False


# --------------------------------------------------------------------------- #
# DPI
# --------------------------------------------------------------------------- #
def enable_dpi_awareness() -> None:
    """尽早声明 DPI 感知，避免登记窗口在高 DPI 下被系统位图拉伸而模糊。"""
    global _dpi_configured
    if _dpi_configured or os.name != "nt":
        _dpi_configured = True
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # PROCESS_SYSTEM_DPI_AWARE
    except Exception:  # noqa: BLE001 - 老系统退回旧接口
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:  # noqa: BLE001
            pass
    _dpi_configured = True


# --------------------------------------------------------------------------- #
# 单实例
# --------------------------------------------------------------------------- #
class SingleInstance:
    """命名互斥体 ``Global\\HostMonitorAgent``（失败回退 Local\\）。"""

    def __init__(self) -> None:
        self.handle: int | None = None
        self.mutex_name = MUTEX_NAME
        self.already_running = False
        if os.name == "nt":
            self._acquire()

    def _create(self, name: str) -> tuple[int | None, int]:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.restype = wintypes.HANDLE
        kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
        ctypes.set_last_error(0)
        handle = kernel32.CreateMutexW(None, True, name)
        return handle, ctypes.get_last_error()

    def _acquire(self) -> None:
        handle, error = self._create(MUTEX_NAME)
        if not handle or error == ERROR_ACCESS_DENIED:
            # 普通用户可能没有 SeCreateGlobalPrivilege：退回会话级互斥体
            _log.info("无法创建全局互斥体（错误码 %s），回退到 %s", error, LOCAL_MUTEX_NAME)
            handle, error = self._create(LOCAL_MUTEX_NAME)
            self.mutex_name = LOCAL_MUTEX_NAME

        if not handle:
            _log.warning("创建单实例互斥体失败（错误码 %s），按首次启动处理", error)
            return

        self.handle = handle
        self.already_running = error == ERROR_ALREADY_EXISTS
        if self.already_running:
            _log.info("检测到已运行的实例（互斥体 %s）", self.mutex_name)

    def release(self) -> None:
        if self.handle and os.name == "nt":
            try:
                ctypes.WinDLL("kernel32", use_last_error=True).CloseHandle(self.handle)
            except Exception:  # noqa: BLE001
                pass
            self.handle = None


def notify_existing_instance(message: str = "notify") -> bool:
    """通过命名管道通知已存在的实例（让它弹一个托盘提示）。"""
    if os.name != "nt":
        return False
    try:
        import win32file
    except ImportError:
        return False
    handle = None
    try:
        handle = win32file.CreateFile(
            PIPE_NAME,
            win32file.GENERIC_WRITE,
            0,
            None,
            win32file.OPEN_EXISTING,
            0,
            None,
        )
        win32file.WriteFile(handle, message.encode("utf-8"))
        return True
    except Exception:  # noqa: BLE001 - 对方未监听时直接放弃
        return False
    finally:
        if handle is not None:
            try:
                win32file.CloseHandle(handle)
            except Exception:  # noqa: BLE001
                pass


def start_notify_server(on_message, stop_event: threading.Event) -> threading.Thread | None:
    """在后台线程监听命名管道；收到文本消息后回调 ``on_message(text)``。"""
    if os.name != "nt":
        return None
    try:
        import win32file
        import win32pipe
    except ImportError:
        _log.debug("未安装 pywin32，跳过实例间通知服务")
        return None

    def serve() -> None:
        while not stop_event.is_set():
            handle = None
            try:
                handle = win32pipe.CreateNamedPipe(
                    PIPE_NAME,
                    win32pipe.PIPE_ACCESS_INBOUND,
                    win32pipe.PIPE_TYPE_BYTE | win32pipe.PIPE_READMODE_BYTE | win32pipe.PIPE_WAIT,
                    1,
                    0,
                    0,
                    0,
                    None,
                )
                win32pipe.ConnectNamedPipe(handle, None)
                # pywin32 的 ReadFile 返回 (hresult, data)，注意不要取错元组位置
                _result, data = win32file.ReadFile(handle, 64)
                text = bytes(data).decode("utf-8", errors="replace").strip() or "notify"
                try:
                    on_message(text)
                except Exception:  # noqa: BLE001
                    _log.debug("处理实例通知失败", exc_info=True)
            except Exception:  # noqa: BLE001 - 轮询式重建，退出时自然结束
                stop_event.wait(0.5)
            finally:
                if handle is not None:
                    try:
                        win32file.CloseHandle(handle)
                    except Exception:  # noqa: BLE001
                        pass

    thread = threading.Thread(target=serve, name="notify-server", daemon=True)
    thread.start()
    return thread


# --------------------------------------------------------------------------- #
# 开机自启（HKCU\...\Run）
# --------------------------------------------------------------------------- #
def startup_command() -> str:
    """返回写入 Run 项的启动命令。"""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --tray'

    # 源码运行：优先用 pythonw 避免黑框，直接执行 run_agent.py
    executable = Path(sys.executable)
    pythonw = executable.with_name("pythonw.exe")
    launcher = Path(__file__).resolve().parent.parent / "run_agent.py"
    if launcher.exists():
        interpreter = pythonw if pythonw.exists() else executable
        return f'"{interpreter}" "{launcher}" --tray'
    interpreter = pythonw if pythonw.exists() else executable
    return f'"{interpreter}" -m hwm_agent --tray'


def autostart_location() -> str:
    """返回自启项所在位置：``HKCU`` / ``HKLM`` / 空字符串。"""
    if os.name != "nt":
        return ""
    try:
        import winreg
    except ImportError:
        return ""

    for label, root in (("HKCU", winreg.HKEY_CURRENT_USER), ("HKLM", winreg.HKEY_LOCAL_MACHINE)):
        try:
            with winreg.OpenKey(root, RUN_KEY) as key:
                value, _ = winreg.QueryValueEx(key, RUN_VALUE_NAME)
                if isinstance(value, str) and value.strip():
                    return label
        except OSError:
            continue
    return ""


def autostart_enabled() -> bool:
    return bool(autostart_location())


def set_autostart(enabled: bool) -> tuple[bool, str]:
    """写入 / 删除自启项，返回 (是否成功, 说明)。"""
    if os.name != "nt":
        return False, "当前系统不支持注册表自启"

    try:
        import winreg
    except ImportError:
        return False, "缺少 winreg 模块"

    command = startup_command()
    if enabled:
        try:
            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, RUN_VALUE_NAME, 0, winreg.REG_SZ, command)
            return True, "已设置开机自动启动"
        except OSError as exc:
            return False, f"设置开机自启失败：{exc}"

    removed = False
    errors: list[str] = []
    for label, root in (("HKCU", winreg.HKEY_CURRENT_USER), ("HKLM", winreg.HKEY_LOCAL_MACHINE)):
        try:
            with winreg.OpenKey(root, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, RUN_VALUE_NAME)
                removed = True
        except FileNotFoundError:
            continue
        except OSError as exc:
            errors.append(f"{label}: {exc}")
    if removed:
        return True, "已取消开机自动启动"
    if errors:
        return False, "取消开机自启失败：" + "；".join(errors)
    return True, "开机自启原本未启用"


def open_path(path: Path | str) -> bool:
    """用系统默认程序打开文件 / 文件夹。"""
    try:
        if os.name == "nt":
            os.startfile(str(path))  # type: ignore[attr-defined]
        else:  # pragma: no cover
            import subprocess

            subprocess.Popen(["xdg-open", str(path)])
        return True
    except OSError as exc:
        _log.warning("打开 %s 失败：%s", path, exc)
        return False
