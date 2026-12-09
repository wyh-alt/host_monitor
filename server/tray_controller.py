"""服务端托盘控制器。

双击 exe（或安装包快捷方式）时启动：
- 后台线程运行 uvicorn（与 headless 模式共用同一套 app）；
- 系统托盘图标提供状态、打开监控/管理/API 文档、数据目录、日志、重启、退出；
- 可切换当前用户的开机自启（HKCU Run）。

headless 模式（计划任务/服务）仍由 hwm_server_entry.py --headless 提供。
"""
from __future__ import annotations

import ctypes
import logging
import os
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path
from typing import Optional

log = logging.getLogger("hwm.tray")

_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_RUN_VALUE = "HostMonitorServer"
_MUTEX_NAME = "Local\\HostMonitorServerTray"
_mutex_handle = None


class ServerController:
    """在后台线程中运行/停止 uvicorn。"""

    def __init__(self, host: str, port: int):
        self.host = host
        self.port = port
        self.server = None
        self.thread: Optional[threading.Thread] = None
        self.error = ""

    def healthy(self) -> bool:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/healthz", timeout=0.8) as response:
                return response.status == 200
        except (urllib.error.URLError, OSError, ValueError):
            return False

    def alive(self) -> bool:
        return bool(self.thread and self.thread.is_alive())

    def start(self) -> bool:
        if self.alive():
            return True
        import uvicorn

        from app.main import app

        self.error = ""
        try:
            config = uvicorn.Config(
                app,
                host=self.host,
                port=self.port,
                log_level="info",
                access_log=False,
                log_config=None,
            )
            self.server = uvicorn.Server(config)
            self.thread = threading.Thread(target=self._run, name="hwm-uvicorn", daemon=True)
            self.thread.start()
        except Exception as exc:  # noqa: BLE001
            self.error = str(exc)
            log.exception("服务启动失败")
            return False

        for _ in range(100):
            if self.healthy():
                log.info("服务端托盘：服务已就绪 http://127.0.0.1:%s", self.port)
                return True
            if not self.alive():
                break
            time.sleep(0.1)

        if not self.error:
            self.error = "启动超时，端口可能被占用"
        log.error("服务端托盘：%s", self.error)
        return False

    def _run(self) -> None:
        try:
            self.server.run()
        except BaseException as exc:  # noqa: BLE001
            self.error = str(exc)
            log.exception("uvicorn 运行异常")

    def stop(self) -> None:
        if self.server is not None:
            log.info("服务端托盘：正在停止服务…")
            self.server.should_exit = True
        if self.thread is not None:
            self.thread.join(timeout=8)
        self.server = None
        self.thread = None


# ---------------------------------------------------------------- 开机自启


def _launch_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --tray'
    script = Path(__file__).resolve().parent / "hwm_server_entry.py"
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    interpreter = pythonw if pythonw.exists() else Path(sys.executable)
    return f'"{interpreter}" "{script}" --tray'


def autostart_enabled() -> bool:
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as key:
            value, _ = winreg.QueryValueEx(key, _RUN_VALUE)
        return bool(value)
    except (OSError, ImportError):
        return False


def set_autostart(enabled: bool) -> None:
    import winreg

    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, _RUN_VALUE, 0, winreg.REG_SZ, _launch_command())
        else:
            try:
                winreg.DeleteValue(key, _RUN_VALUE)
            except FileNotFoundError:
                pass


# ---------------------------------------------------------------- 托盘


def _single_instance() -> bool:
    global _mutex_handle
    kernel32 = ctypes.windll.kernel32
    _mutex_handle = kernel32.CreateMutexW(None, False, _MUTEX_NAME)
    return kernel32.GetLastError() != 183  # ERROR_ALREADY_EXISTS


def _load_icon():
    from PIL import Image, ImageDraw

    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    for candidate in (root / "assets" / "server.ico", root.parent / "agent" / "assets" / "hwm.ico"):
        if candidate.exists():
            return Image.open(candidate)
    # 兜底：运行时绘制品牌三柱图标
    image = Image.new("RGBA", (64, 64), (17, 23, 31, 255))
    draw = ImageDraw.Draw(image)
    for index, height in enumerate((22, 36, 50)):
        draw.rectangle([14 + index * 13, 56 - height, 22 + index * 13, 56], fill=(77, 143, 196, 255))
    return image


def run_tray(host: str, port: int, data_dir: Path) -> int:
    if os.name != "nt":
        log.warning("托盘模式仅支持 Windows，回退 headless")
        return 1

    if not _single_instance():
        webbrowser.open(f"http://127.0.0.1:{port}/")
        return 0

    import pystray
    from PIL import ImageDraw

    controller = ServerController(host, port)
    controller.start()

    icon = pystray.Icon("host-monitor-server", _load_icon(), "Host Monitor 服务端", menu=None)
    base_url = f"http://127.0.0.1:{port}"

    def open_path(path: str) -> None:
        webbrowser.open(base_url + path)

    def open_data(icon_obj, item) -> None:
        os.startfile(str(data_dir))  # type: ignore[attr-defined]

    def open_log(icon_obj, item) -> None:
        log_file = data_dir / "server.log"
        if log_file.exists():
            os.startfile(str(log_file))  # type: ignore[attr-defined]
        else:
            open_data(icon_obj, item)

    def status_text(item=None) -> str:
        if controller.alive() and controller.healthy():
            return f"运行中 · {base_url}"
        if controller.alive():
            return "正在启动…"
        if controller.healthy():
            return "运行中 · 外部实例"
        if controller.error:
            return f"未运行 · {controller.error[:42]}"
        return "未运行"

    def refresh() -> None:
        icon.title = f"Host Monitor 服务端 · {status_text()}"
        icon.update_menu()

    def toggle_autostart(icon_obj, item) -> None:
        try:
            set_autostart(not autostart_enabled())
        except OSError as exc:
            log.warning("切换开机自启失败：%s", exc)
        icon_obj.update_menu()

    def restart(icon_obj, item) -> None:
        controller.stop()
        controller.start()
        refresh()

    def quit_app(icon_obj, item) -> None:
        controller.stop()
        icon_obj.stop()

    icon.menu = pystray.Menu(
        pystray.MenuItem(status_text, None, enabled=False),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("打开监控总览", lambda i, it: open_path("/"), default=True),
        pystray.MenuItem("打开管理配置", lambda i, it: open_path("/admin")),
        pystray.MenuItem("打开 API 文档", lambda i, it: open_path("/api-docs")),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("打开数据目录", open_data),
        pystray.MenuItem("查看服务日志", open_log),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("开机自动启动", toggle_autostart, checked=lambda item: autostart_enabled()),
        pystray.MenuItem("重启服务", restart),
        pystray.MenuItem("退出", quit_app),
    )

    def on_setup(icon_obj) -> None:
        icon_obj.visible = True
        log.info("服务端托盘图标已显示")

    log.info("服务端托盘已启动：%s", base_url)
    try:
        icon.run(setup=on_setup)
    finally:
        controller.stop()
        log.info("服务端托盘已退出")
    return 0
