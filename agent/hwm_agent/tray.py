"""系统托盘：图标、菜单、状态行、开机自启。

图标由 Pillow 在运行时绘制（深灰底 + 钢蓝三根柱状条），不依赖外部资源文件，
因此单文件 exe 与源码运行表现一致。菜单项文本是动态回调，状态行会随上报刷新。
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Any

from .icon import draw_icon
from .winutil import autostart_enabled, autostart_location, set_autostart

_log = logging.getLogger(__name__)

try:  # 托盘是本程序的主入口之一，但缺少依赖时应降级为无托盘运行
    import pystray
except ImportError:  # pragma: no cover
    pystray = None  # type: ignore[assignment]


class TrayController:
    """封装 pystray.Icon 的生命周期，供 AgentApp 调用。"""

    def __init__(self, app: Any) -> None:
        self.app = app
        self.icon: Any = None
        self._thread: threading.Thread | None = None
        self._started = threading.Event()
        self._text = "正在启动"
        self._last_refresh = 0.0

    # ------------------------------------------------------------------ #
    @property
    def available(self) -> bool:
        return pystray is not None

    def start(self) -> bool:
        if pystray is None:
            _log.warning("pystray 不可用，将不显示托盘图标")
            return False
        if self._thread is not None:
            return True

        self._thread = threading.Thread(target=self._run, name="tray", daemon=True)
        self._thread.start()
        self._started.wait(timeout=5.0)
        return True

    def _run(self) -> None:
        assert pystray is not None
        try:
            self.icon = pystray.Icon(
                "HostMonitorAgent",
                icon=draw_icon(64),
                title=self._tooltip(),
                menu=self._build_menu(),
            )
            self._started.set()
            self.icon.run()
        except Exception:  # noqa: BLE001 - 托盘失败不应让进程退出
            _log.exception("托盘图标启动失败")
            self._started.set()

    def _build_menu(self) -> Any:
        assert pystray is not None
        MenuItem = pystray.MenuItem
        Menu = pystray.Menu

        return Menu(
            MenuItem(lambda _item: self._text, None, enabled=False),
            Menu.SEPARATOR,
            MenuItem("打开监控总览", lambda: self.app.open_overview(), default=True),
            MenuItem("打开本机详情", lambda: self.app.open_host_detail()),
            Menu.SEPARATOR,
            MenuItem("重新登记…", lambda: self.app.request_registration(force=True)),
            MenuItem("查看日志", lambda: self.app.open_log()),
            Menu.SEPARATOR,
            MenuItem(
                "开机自动启动",
                lambda: self.app.toggle_autostart(),
                checked=lambda _item: autostart_enabled(),
            ),
            Menu.SEPARATOR,
            MenuItem("退出", lambda: self.app.quit()),
        )

    # ------------------------------------------------------------------ #
    def _tooltip(self) -> str:
        name = getattr(self.app, "display_name", "") or "主机监控"
        return f"主机监控 · {name}"

    def update_status(self, text: str, *, force: bool = False) -> None:
        """刷新菜单首行的状态文本；节流避免频繁重建菜单。"""
        self._text = text
        now = time.monotonic()
        if not force and (now - self._last_refresh) < 2.0:
            return
        self.refresh_menu()

    def refresh_menu(self) -> None:
        if self.icon is None:
            return
        self._last_refresh = time.monotonic()
        try:
            self.icon.update_menu()
        except Exception:  # noqa: BLE001 - 菜单被打开时更新可能失败
            _log.debug("刷新托盘菜单失败", exc_info=True)

    def notify(self, message: str, title: str = "主机监控") -> None:
        if self.icon is None:
            return
        try:
            self.icon.notify(message, title)
        except Exception:  # noqa: BLE001
            _log.debug("托盘通知失败", exc_info=True)

    def stop(self) -> None:
        icon = self.icon
        if icon is not None:
            try:
                icon.stop()
            except Exception:  # noqa: BLE001
                _log.debug("停止托盘图标失败", exc_info=True)
            self.icon = None

    # ------------------------------------------------------------------ #
    # 开机自启（供菜单与安装后初始化使用）
    # ------------------------------------------------------------------ #
    @staticmethod
    def autostart_status_text() -> str:
        location = autostart_location()
        if location == "HKCU":
            return "已启用（当前用户）"
        if location == "HKLM":
            return "已启用（所有用户）"
        return "未启用"

    @staticmethod
    def apply_autostart(enabled: bool) -> tuple[bool, str]:
        return set_autostart(enabled)
