"""进程级编排：托盘线程 + 采集上报线程 + 主线程 UI 队列。

设计要点：
- 托盘运行在独立线程（pystray 在 Windows 上自建消息循环）
- tkinter 一律在主线程创建 / 销毁，避免 Tcl 跨线程崩溃
- 上报线程出错只影响链路状态，采集循环继续
- 收到 401/403 时标记令牌失效、弹托盘提示并只打开一次登记窗口
"""

from __future__ import annotations

import json
import logging
import queue
import socket
import sys
import threading
import time
import webbrowser
from typing import Any

from .client import ApiError, LinkStatus, ReportClient, Reporter
from .collector import Collector
from .config import AgentConfig
from .registration import run_registration
from .tray import TrayController
from .winutil import autostart_enabled, set_autostart, start_notify_server

_log = logging.getLogger(__name__)


class AgentApp:
    """一个被控端实例的全部运行时状态。"""

    def __init__(self, config: AgentConfig, *, server_hint: str | None = None, logger: logging.Logger | None = None) -> None:
        self.config = config
        self.server_hint = server_hint
        self.log = logger or _log

        self.collector = Collector(logger=self.log)
        self.tray = TrayController(self)

        self.quit_event = threading.Event()
        self._ui_queue: queue.Queue[tuple[str, Any]] = queue.Queue()
        self._status_lock = threading.Lock()
        self.status = LinkStatus()
        self.status.message = "正在启动"

        self.reporter: Reporter | None = None
        self._reporter_thread: threading.Thread | None = None
        self._reporter_client: ReportClient | None = None

        self._register_open = False
        self._token_notified = False
        self._shutdown_done = False
        self._notify_thread: threading.Thread | None = None
        self._just_enrolled = False

    # ------------------------------------------------------------------ #
    # 属性
    # ------------------------------------------------------------------ #
    @property
    def display_name(self) -> str:
        return self.config.display_name or _hostname_upper()

    @property
    def is_enrolled(self) -> bool:
        return self.config.is_enrolled

    # ------------------------------------------------------------------ #
    # 生命周期
    # ------------------------------------------------------------------ #
    def ensure_registered(self, force: bool = False) -> bool:
        """确保本机已登记；必要时显示登记窗口（必须在主线程调用）。"""
        if self.config.is_enrolled and not force:
            return True
        return self._open_registration(force=force)

    def run(self) -> int:
        """托盘模式主循环（阻塞，直到用户选择退出）。"""
        self._start_notify_server()
        if not self.tray.start():
            self.log.warning("托盘不可用，将只在后台运行")

        if self._just_enrolled:
            self.tray.notify("登记成功，已开始上报", "主机监控")
            self._just_enrolled = False
        self.tray.update_status(self._status_text(self.status), force=True)

        if self.config.is_enrolled:
            # 登记回调里可能已经启动过上报线程，这里只在没有时补启动
            if self.reporter is None:
                self._start_reporter()
            self._ensure_autostart()
        else:
            self.log.warning("当前未登记，仅驻留托盘；可通过菜单「重新登记…」接入")

        self._controller_loop()
        self._shutdown()
        return 0

    def run_headless(self, once: bool = False) -> int:
        """无托盘模式：``--once`` 打印一次 JSON；否则持续采集打印（已登记时同时上报）。"""
        if once:
            # 预热 1 秒，让 CPU / 网络 / 进程速率有两次采样可比
            time.sleep(1.0)
            snapshot = self.collector.collect()
            self._print_json(self._payload(snapshot), indent=2)
            self.collector.close()
            return 0

        try:
            if self.config.is_enrolled:
                self._start_reporter(print_snapshots=True)
                while not self.quit_event.wait(0.5):
                    pass
            else:
                self.log.info("未登记，仅输出采集数据")
                # 先等 1 秒，让第一次 CPU/网络/进程速率有可比较的采样窗口
                if self.quit_event.wait(1.0):
                    return 0
                while not self.quit_event.is_set():
                    snapshot = self.collector.collect()
                    self._print_json(self._payload(snapshot))
                    self.quit_event.wait(self.config.effective_interval)
        except KeyboardInterrupt:  # pragma: no cover - 交互式终止
            self.log.info("收到中断信号，准备退出")
        finally:
            self._shutdown()
        return 0

    def quit(self) -> None:
        """请求退出（可从任意线程调用）。"""
        self.quit_event.set()
        try:
            self._ui_queue.put(("quit", None))
        except Exception:  # noqa: BLE001
            pass

    def _controller_loop(self) -> None:
        while not self.quit_event.is_set():
            try:
                command, argument = self._ui_queue.get(timeout=0.4)
            except queue.Empty:
                continue
            if command == "register":
                self._open_registration(force=bool(argument))
            elif command == "quit":
                break

    def _shutdown(self) -> None:
        if self._shutdown_done:
            return
        self._shutdown_done = True
        self.log.info("正在退出：停止上报与采集")

        self.quit_event.set()
        reporter = self.reporter
        if reporter is not None:
            reporter.stop()
        thread = self._reporter_thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=3.0)

        if self._reporter_client is not None:
            self._reporter_client.close()
            self._reporter_client = None

        self.collector.close()
        self.tray.stop()

        # 退出时落一次配置（保留最近的服务端下发的间隔等状态）
        if self.config.is_enrolled:
            try:
                self.config.save()
            except OSError as exc:
                self.log.warning("退出时保存配置失败：%s", exc)
        self.log.info("已退出")

    # ------------------------------------------------------------------ #
    # 上报
    # ------------------------------------------------------------------ #
    def _start_reporter(self, print_snapshots: bool = False) -> None:
        if not self.config.is_enrolled:
            return
        self._stop_reporter()

        client = ReportClient(
            self.config.base_url,
            self.config.agent_token,
            logger=self.log,
        )
        reporter = Reporter(
            client,
            self.collector,
            report_interval=self.config.effective_interval,
            collect_processes=self.config.collect_processes,
            agent_id=self.config.agent_id,
            on_status=self._on_status,
            on_token_invalid=self._on_token_invalid,
            on_snapshot=self._print_json if print_snapshots else None,
            logger=self.log,
        )
        self.reporter = reporter
        self._reporter_client = client
        thread = threading.Thread(target=reporter.run, name="reporter", daemon=True)
        self._reporter_thread = thread
        thread.start()
        self.log.info(
            "开始上报：server=%s agent_id=%s interval=%ss",
            self.config.base_url,
            self.config.agent_id,
            self.config.effective_interval,
        )

    def _stop_reporter(self) -> None:
        reporter = self.reporter
        if reporter is None:
            return
        reporter.stop()
        thread = self._reporter_thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)
        if self._reporter_client is not None:
            self._reporter_client.close()
            self._reporter_client = None
        self.reporter = None
        self._reporter_thread = None

    def _on_status(self, status: LinkStatus) -> None:
        with self._status_lock:
            self.status = LinkStatus(
                connected=status.connected,
                pending=status.pending,
                cpu=status.cpu,
                gpu=status.gpu,
                message=status.message,
                failures=status.failures,
                last_ok_ts=status.last_ok_ts,
            )
            text = self._status_text(status)

        if status.connected and status.pending:
            self.log.debug("上报成功，等待管理员审批")
        self.tray.update_status(text)

    def _on_token_invalid(self, error: ApiError) -> None:
        if self._token_notified:
            return
        self._token_notified = True
        self.log.warning("登记令牌失效：%s", error.message)
        self.tray.notify("登记已失效，请重新登记", "主机监控")
        self._ui_queue.put(("register", True))

    def _status_text(self, status: LinkStatus) -> str:
        if status.connected:
            parts = ["已连接"]
            if status.pending:
                parts.append("待审批")
        elif status.message == "登记已失效":
            parts = ["登记已失效"]
        elif status.failures:
            parts = ["重连中"]
        else:
            parts = ["正在连接"]

        metrics = ""
        if status.cpu is not None:
            metrics = f"CPU {status.cpu:.0f}%"
        if status.gpu is not None:
            metrics = f"{metrics} GPU {status.gpu:.0f}%".strip()
        if metrics:
            parts.append(metrics)
        return " · ".join(parts)

    # ------------------------------------------------------------------ #
    # 登记
    # ------------------------------------------------------------------ #
    def request_registration(self, force: bool = True) -> None:
        """从托盘线程请求打开登记窗口（转到主线程执行）。"""
        self._ui_queue.put(("register", force))

    def _open_registration(self, force: bool = False) -> bool:
        if self._register_open:
            return False
        self._register_open = True
        try:
            ok = run_registration(
                self.config,
                server_hint=self.server_hint,
                key_hint=None,
                force=force,
                on_enrolled=self._on_enrolled,
            )
        except Exception:  # noqa: BLE001 - 窗口异常不能让后台线程带崩
            self.log.exception("登记窗口异常")
            return False
        finally:
            self._register_open = False
        return ok

    def _on_enrolled(self, config: AgentConfig) -> None:
        """登记窗口保存配置后的回调（主线程）。"""
        self._token_notified = False
        self._just_enrolled = True
        self.tray.update_status(self._status_text(self.status), force=True)
        if not self.quit_event.is_set():
            # 重新登记时替换掉可能已失效的旧上报线程
            self._start_reporter()
            self._ensure_autostart()
            # 托盘此时可能尚未启动，通知失败无妨，run() 里会补一次
            self.tray.notify("登记成功，已开始上报", "主机监控")
        self.log.info("登记完成：%s (%s)", config.display_name, config.agent_id)

    def _ensure_autostart(self) -> None:
        """首次登记后按配置开启开机自启（安装包任务也可能已写入）。"""
        if not self.config.autostart or autostart_enabled():
            return
        ok, message = set_autostart(True)
        self.log.info("初始化开机自启：%s（%s）", message, "成功" if ok else "失败")
        if ok:
            self.tray.refresh_menu()

    # ------------------------------------------------------------------ #
    # 托盘动作
    # ------------------------------------------------------------------ #
    def open_overview(self) -> None:
        url = (self.config.base_url or "").rstrip("/") + "/"
        self._open_url(url)

    def open_host_detail(self) -> None:
        if not self.config.agent_id:
            self.open_overview()
            return
        url = f"{self.config.base_url.rstrip('/')}/host/{self.config.agent_id}"
        self._open_url(url)

    def _open_url(self, url: str) -> None:
        try:
            webbrowser.open(url)
            self.log.info("打开监控页面：%s", url)
        except Exception as exc:  # noqa: BLE001
            self.log.warning("打开浏览器失败：%s", exc)

    def open_log(self) -> None:
        from .logging_setup import log_file
        from .winutil import open_path

        path = log_file()
        if not open_path(path):
            self.tray.notify(f"无法打开日志文件：{path}", "主机监控")

    def toggle_autostart(self) -> None:
        target = not autostart_enabled()
        ok, message = set_autostart(target)
        self.log.info("切换开机自启（%s）：%s", target, message)
        self.tray.refresh_menu()
        if ok:
            self.config.autostart = target
            try:
                self.config.save()
            except OSError as exc:
                self.log.warning("保存开机自启状态失败：%s", exc)
        self.tray.notify(message, "开机自动启动")

    # ------------------------------------------------------------------ #
    # 辅助
    # ------------------------------------------------------------------ #
    def _start_notify_server(self) -> None:
        def on_message(text: str) -> None:
            self.log.info("收到另一个实例的通知：%s", text)
            if text == "register":
                # 第二个实例带 --register 启动：把登记窗口交给当前实例打开
                self.request_registration(force=True)
            else:
                self.tray.notify("主机监控已在运行", "主机监控")

        self._notify_thread = start_notify_server(on_message, self.quit_event)

    def _payload(self, snapshot: dict[str, Any]) -> dict[str, Any]:
        return {
            "agent_id": self.config.agent_id,
            "agent_version": _version(),
            "timestamp": int(time.time()),
            **snapshot,
        }

    @staticmethod
    def _print_json(payload: dict[str, Any], indent: int | None = None) -> None:
        stream = sys.stdout
        if stream is None:  # windowed exe 且未重定向
            return
        text = json.dumps(payload, ensure_ascii=False, indent=indent)
        try:
            # 重定向到文件/管道时固定 UTF-8，保证消费方按 UTF-8 解析不会乱码；
            # 控制台场景沿用系统编码，避免中文在 GBK 控制台下显示异常。
            if not stream.isatty() and hasattr(stream, "buffer"):
                stream.buffer.write(text.encode("utf-8") + b"\n")
                stream.buffer.flush()
            else:
                print(text, flush=True)
        except (OSError, ValueError):
            pass


def _hostname_upper() -> str:
    try:
        return (socket.gethostname() or "HOST").upper()
    except OSError:
        return "HOST"


def _version() -> str:
    from . import __version__

    return __version__
