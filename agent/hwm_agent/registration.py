"""主机登记窗口（tkinter + ttk）。

视觉规范：浅色底 ``#f4f5f7`` + 白色内容区 + 1px ``#d7dbe0`` 分隔线，
主按钮 ``#2f5d80`` 白字，字体「Microsoft YaHei UI」9pt，扁平、无圆角渐变、无 emoji。

交互约定：
- 「测试连接」请求 ``GET {server}/healthz``
- 「登记并启动」请求 ``POST /api/agent/register``，成功后保存配置并回调上层
- 网络请求全部在后台线程执行，结果经队列回到 Tk 主线程，避免窗口卡死
- 错误以红字就地提示（``#b4463f``），不弹 messagebox（仅「重新登记」需要确认）
"""

from __future__ import annotations

import logging
import queue
import socket
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Any, Callable

import requests

from . import __version__
from .client import ApiError, check_health, normalize_server_url, register_host
from .collector import Collector
from .config import AgentConfig, clamp_interval, default_server_url, read_bootstrap
from .winutil import enable_dpi_awareness

_log = logging.getLogger(__name__)

FONT_FAMILY = "Microsoft YaHei UI"
BG = "#f4f5f7"
SURFACE = "#ffffff"
BORDER = "#d7dbe0"
TEXT = "#1f2933"
MUTED = "#6b7785"
PRIMARY = "#2f5d80"
PRIMARY_ACTIVE = "#28506e"
SECONDARY_ACTIVE = "#eef1f4"
DANGER = "#b4463f"
OK = "#3f7a5a"
DISABLED_FG = "#9aa5b1"

BASE_WIDTH = 520
BASE_HEIGHT = 460


# --------------------------------------------------------------------------- #
# 对外入口
# --------------------------------------------------------------------------- #
def run_registration(
    config: AgentConfig,
    *,
    server_hint: str | None = None,
    key_hint: str | None = None,
    force: bool = False,
    on_enrolled: Callable[[AgentConfig], None] | None = None,
) -> bool:
    """显示登记窗口并阻塞直到关闭。返回是否登记成功。

    已登记且 ``force=False`` 时展示只读摘要；点击「重新登记」后重新打开可编辑表单。
    """
    enable_dpi_awareness()
    force_edit = force

    while True:
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            _log.error("无法创建登记窗口：%s", exc)
            return False

        window = _RegistrationWindow(root, config, server_hint, key_hint, force_edit)
        try:
            root.mainloop()
        except KeyboardInterrupt:  # pragma: no cover - 控制台调试时
            window.action = "close"
        finally:
            try:
                if root.winfo_exists():
                    root.destroy()
            except tk.TclError:
                pass

        if window.action == "reregister":
            force_edit = True
            continue
        if window.result and on_enrolled is not None:
            try:
                on_enrolled(config)
            except Exception:  # noqa: BLE001 - 回调失败不应阻塞窗口关闭
                _log.debug("登记成功回调异常", exc_info=True)
        return window.result


# --------------------------------------------------------------------------- #
# 窗口实现
# --------------------------------------------------------------------------- #
class _RegistrationWindow:
    def __init__(
        self,
        root: tk.Tk,
        config: AgentConfig,
        server_hint: str | None,
        key_hint: str | None,
        force: bool,
    ) -> None:
        self.root = root
        self.config = config
        self.server_hint = server_hint
        self.key_hint = key_hint
        self.readonly = config.is_enrolled and not force

        self.result = False
        self.action = "close"
        self.busy = False
        self._queue: queue.Queue[tuple[str, Any]] = queue.Queue()
        self._action_buttons: list[tk.Button] = []
        self._icon_ref: Any = None

        self._init_root()
        self._init_style()
        self._build()
        self._place_window()
        self._poll()

    # ------------------------------------------------------------------ #
    # 基础
    # ------------------------------------------------------------------ #
    def _scale(self) -> float:
        try:
            return min(1.75, max(1.0, self.root.winfo_fpixels("1i") / 96.0))
        except tk.TclError:
            return 1.0

    def px(self, value: int) -> int:
        """逻辑像素换算（按系统 DPI 缩放，低 DPI 下等于原值）。"""
        return int(round(value * self._scale()))

    def _font(self, size: int = 9, weight: str = "normal") -> tuple[str, int, str]:
        return (FONT_FAMILY, size, weight)

    def _init_root(self) -> None:
        self.root.title("主机监控 · 登记本机")
        self.root.configure(bg=BG)
        self.root.resizable(False, False)
        self.root.protocol("WM_DELETE_WINDOW", self._on_quit)
        # 键盘快捷键：回车登记、Ctrl+T 测试连接、Esc 关闭
        self.root.bind("<Escape>", lambda _event: self._on_quit())
        try:
            from .icon import draw_icon
            from PIL import ImageTk

            self._icon_ref = ImageTk.PhotoImage(draw_icon(64))
            self.root.iconphoto(True, self._icon_ref)
        except Exception:  # noqa: BLE001 - 图标失败不影响登记
            _log.debug("设置窗口图标失败", exc_info=True)

    def _init_style(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(
            "Hwm.Horizontal.TProgressbar",
            troughcolor="#e7eaee",
            background=PRIMARY,
            bordercolor=BORDER,
            lightcolor=PRIMARY,
            darkcolor=PRIMARY,
            thickness=self.px(4),
        )

    # ------------------------------------------------------------------ #
    # 布局
    # ------------------------------------------------------------------ #
    def _build(self) -> None:
        outer = tk.Frame(self.root, bg=BG)
        outer.pack(fill="both", expand=True, padx=self.px(18), pady=self.px(14))

        self._build_header(outer)

        self.card = tk.Frame(outer, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1)
        self.card.pack(fill="both", expand=True, pady=(self.px(12), self.px(10)))

        if self.readonly:
            self._build_summary()
        else:
            self._build_form()

        hint = (
            "如需更换服务端地址或显示名称，请点击「重新登记」。"
            if self.readonly
            else "登记成功后将驻留系统托盘，每 5 秒上报一次采集数据。"
        )
        tk.Label(
            outer,
            text=hint,
            font=self._font(8),
            fg=MUTED,
            bg=BG,
            anchor="w",
        ).pack(fill="x")

    def _build_header(self, parent: tk.Widget) -> None:
        header = tk.Frame(parent, bg=BG)
        header.pack(fill="x")

        logo = tk.Canvas(header, width=self.px(26), height=self.px(26), bg=BG, highlightthickness=0)
        logo.pack(side="left", padx=(0, self.px(10)))
        size = self.px(26)
        logo.create_rectangle(0, 0, size, size, fill="#141a21", outline="")
        bar = max(2, self.px(4))
        gap = max(1, self.px(2))
        base_y = size - self.px(5)
        heights = (int(size * 0.34), int(size * 0.50), int(size * 0.66))
        left = int(size * 0.20)
        for index, height in enumerate(heights):
            x0 = left + index * (bar + gap)
            logo.create_rectangle(
                x0,
                base_y - height,
                x0 + bar,
                base_y,
                fill="#4d8fc4" if index == 2 else "#2f5d80",
                outline="",
            )

        titles = tk.Frame(header, bg=BG)
        titles.pack(side="left", fill="x", expand=True)
        tk.Label(titles, text="主机监控", font=self._font(11, "bold"), fg=TEXT, bg=BG, anchor="w").pack(fill="x")
        subtitle = "本机已登记" if self.readonly else "登记本机到监控后台"
        tk.Label(titles, text=subtitle, font=self._font(8), fg=MUTED, bg=BG, anchor="w").pack(fill="x")

        tk.Label(header, text=f"v{__version__}", font=self._font(8), fg=MUTED, bg=BG).pack(side="right", pady=(self.px(4), 0))

    def _separator(self, parent: tk.Widget, row: int) -> None:
        line = tk.Frame(parent, bg=BORDER, height=1)
        line.grid(row=row, column=0, columnspan=2, sticky="we", pady=(self.px(2), self.px(2)))

    # -- 表单 ---------------------------------------------------------------
    def _build_form(self) -> None:
        bootstrap = read_bootstrap()
        server_default = (
            normalize_server_url(self.server_hint or "")
            or (self.config.server_url if self.config.server_url else "")
            or normalize_server_url(bootstrap.get("server_url") or "")
            or default_server_url()
        )
        key_default = self.key_hint or bootstrap.get("enrollment_key") or ""
        name_default = self.config.display_name or _default_display_name()

        body = tk.Frame(self.card, bg=SURFACE)
        body.pack(fill="both", expand=True, padx=self.px(18), pady=self.px(14))
        body.grid_columnconfigure(1, weight=1)

        self.server_var = tk.StringVar(value=server_default)
        self.key_var = tk.StringVar(value=key_default)
        self.name_var = tk.StringVar(value=name_default)
        self.group_var = tk.StringVar(value=self.config.group)
        self.owner_var = tk.StringVar(value=self.config.owner)
        self.note_var = tk.StringVar(value=self.config.note)

        rows = [
            ("服务端地址", self.server_var),
            ("注册码", self.key_var),
            ("显示名称", self.name_var),
            ("分组", self.group_var),
            ("负责人", self.owner_var),
            ("备注", self.note_var),
        ]
        self._entries: list[tk.Entry] = []
        for row, (label, variable) in enumerate(rows):
            self._entries.append(self._add_field(body, row, label, variable))

        status_row = len(rows)
        self._build_status(body, status_row)

        buttons = tk.Frame(body, bg=SURFACE)
        buttons.grid(row=status_row + 1, column=0, columnspan=2, sticky="we", pady=(self.px(14), 0))

        quit_button = self._button(buttons, "退出", self._on_quit, primary=False, width=6)
        quit_button.pack(side="left")
        self._action_buttons.append(quit_button)

        register_button = self._button(buttons, "登记并启动", self._on_register, primary=True, width=11)
        register_button.pack(side="right")
        self._action_buttons.append(register_button)

        test_button = self._button(buttons, "测试连接", self._on_test, primary=False, width=9)
        test_button.pack(side="right", padx=(0, self.px(8)))
        self._action_buttons.append(test_button)

        self._entries[2].focus_set()
        # 绑定放在控件创建之后，确保按钮已存在
        self.root.bind("<Return>", lambda _event: self._on_register())
        self.root.bind("<Control-t>", lambda _event: self._on_test())
        self.root.bind("<Control-T>", lambda _event: self._on_test())

    def _add_field(self, parent: tk.Widget, row: int, label: str, variable: tk.StringVar) -> tk.Entry:
        tk.Label(
            parent,
            text=label,
            font=self._font(9),
            fg=TEXT,
            bg=SURFACE,
            anchor="w",
            width=10,
        ).grid(row=row, column=0, sticky="w", pady=self.px(6), padx=(0, self.px(12)))

        box = tk.Frame(parent, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1)
        box.grid(row=row, column=1, sticky="we", pady=self.px(6))

        entry = tk.Entry(
            box,
            textvariable=variable,
            font=self._font(9),
            bg=SURFACE,
            fg=TEXT,
            disabledbackground="#f7f8fa",
            disabledforeground=MUTED,
            relief="flat",
            bd=0,
            highlightthickness=0,
            insertbackground=TEXT,
            width=34,
        )
        entry.pack(fill="x", padx=self.px(8), pady=self.px(5))
        entry.bind("<FocusIn>", lambda _event: box.configure(highlightbackground=PRIMARY))
        entry.bind("<FocusOut>", lambda _event: box.configure(highlightbackground=BORDER))
        return entry

    def _build_status(self, parent: tk.Widget, row: int) -> None:
        wrapper = tk.Frame(parent, bg=SURFACE)
        wrapper.grid(row=row, column=0, columnspan=2, sticky="we", pady=(self.px(10), 0))
        wrapper.grid_columnconfigure(0, weight=1)

        self.status_label = tk.Label(
            wrapper,
            text="填写服务端地址后即可登记；若服务端未开启注册码，注册码可留空。",
            font=self._font(8),
            fg=MUTED,
            bg=SURFACE,
            anchor="w",
            justify="left",
            wraplength=self.px(400),
        )
        self.status_label.grid(row=0, column=0, sticky="we")

        self.progress = ttk.Progressbar(wrapper, mode="indeterminate", style="Hwm.Horizontal.TProgressbar")
        self.progress.grid(row=1, column=0, sticky="we", pady=(self.px(6), 0))
        self.progress.grid_remove()

    # -- 只读摘要 -----------------------------------------------------------
    def _build_summary(self) -> None:
        body = tk.Frame(self.card, bg=SURFACE)
        body.pack(fill="both", expand=True, padx=self.px(18), pady=self.px(14))
        body.grid_columnconfigure(1, weight=1)

        tk.Label(
            body,
            text="本机已登记，以下为当前登记信息。",
            font=self._font(8),
            fg=MUTED,
            bg=SURFACE,
            anchor="w",
        ).grid(row=0, column=0, columnspan=2, sticky="we", pady=(0, self.px(6)))

        row = 1
        for label, value in self.config.summary_lines():
            tk.Label(body, text=label, font=self._font(9), fg=MUTED, bg=SURFACE, anchor="w", width=10).grid(
                row=row, column=0, sticky="w", pady=self.px(6)
            )
            tk.Label(
                body,
                text=value,
                font=self._font(9),
                fg=TEXT,
                bg=SURFACE,
                anchor="w",
                wraplength=self.px(330),
                justify="left",
            ).grid(row=row, column=1, sticky="w", pady=self.px(6))
            row += 1
            if label != "登记时间":
                self._separator(body, row)
                row += 1

        buttons = tk.Frame(body, bg=SURFACE)
        buttons.grid(row=row, column=0, columnspan=2, sticky="we", pady=(self.px(16), 0))

        close_button = self._button(buttons, "关闭", self._on_quit, primary=False, width=6)
        close_button.pack(side="left")
        self._action_buttons.append(close_button)

        reregister_button = self._button(buttons, "重新登记", self._on_reregister, primary=True, width=10)
        reregister_button.pack(side="right")
        self._action_buttons.append(reregister_button)

    # -- 通用控件 -----------------------------------------------------------
    def _button(self, parent: tk.Widget, text: str, command: Callable[[], None], *, primary: bool, width: int) -> tk.Button:
        if primary:
            colors = dict(
                bg=PRIMARY,
                fg="#ffffff",
                activebackground=PRIMARY_ACTIVE,
                activeforeground="#ffffff",
                disabledforeground="#dfe6ee",
                highlightbackground=PRIMARY,
            )
        else:
            colors = dict(
                bg=SURFACE,
                fg=TEXT,
                activebackground=SECONDARY_ACTIVE,
                activeforeground=TEXT,
                disabledforeground=DISABLED_FG,
                highlightbackground=BORDER,
            )
        return tk.Button(
            parent,
            text=text,
            command=command,
            font=self._font(9),
            relief="flat",
            bd=0,
            highlightthickness=1,
            highlightcolor=colors["highlightbackground"],
            padx=self.px(12),
            pady=self.px(5),
            width=width,
            cursor="hand2",
            **colors,
        )

    def _place_window(self) -> None:
        self.root.update_idletasks()
        width = max(self.px(BASE_WIDTH), self.root.winfo_reqwidth())
        height = max(self.px(BASE_HEIGHT), self.root.winfo_reqheight())
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        x = max(0, (screen_w - width) // 2)
        y = max(0, int((screen_h - height) * 0.34))
        self._geometry = f"{width}x{height}+{x}+{y}"
        self.root.geometry(self._geometry)

        # 窗口尚未映射时设置的坐标在 Windows 上可能被系统默认位置覆盖，
        # 因此映射后再应用一次（单次 after 足够，不影响交互）。
        self.root.after(60, self._apply_geometry)

        # 首次运行把窗口带到最前，避免被其他窗口遮住
        try:
            self.root.lift()
            self.root.focus_force()
            self.root.attributes("-topmost", True)
            self.root.after(500, self._drop_topmost)
        except tk.TclError:
            pass

    def _apply_geometry(self) -> None:
        try:
            self.root.geometry(self._geometry)
            self.root.lift()
        except tk.TclError:
            pass

    def _drop_topmost(self) -> None:
        try:
            self.root.attributes("-topmost", False)
        except tk.TclError:
            pass

    # ------------------------------------------------------------------ #
    # 状态与忙碌态
    # ------------------------------------------------------------------ #
    def _set_status(self, text: str, color: str = MUTED) -> None:
        try:
            self.status_label.configure(text=text, fg=color)
        except tk.TclError:
            pass

    def _set_busy(self, busy: bool, text: str | None = None) -> None:
        self.busy = busy
        state = "disabled" if busy else "normal"
        for button in self._action_buttons:
            try:
                button.configure(state=state)
            except tk.TclError:
                pass

        try:
            self.root.configure(cursor="watch" if busy else "")
        except tk.TclError:
            pass

        if busy:
            if text:
                self._set_status(text, MUTED)
            try:
                self.progress.grid()
                self.progress.start(12)
            except tk.TclError:
                pass
        else:
            try:
                self.progress.stop()
                self.progress.grid_remove()
            except tk.TclError:
                pass

    # ------------------------------------------------------------------ #
    # 后台任务与消息泵
    # ------------------------------------------------------------------ #
    def _spawn(self, func: Callable[..., None], *args: Any) -> None:
        threading.Thread(target=func, args=args, daemon=True).start()

    def _poll(self) -> None:
        try:
            while True:
                kind, payload = self._queue.get_nowait()
                self._handle(kind, payload)
        except queue.Empty:
            pass

        try:
            if self.root.winfo_exists():
                self.root.after(120, self._poll)
        except tk.TclError:
            pass

    def _handle(self, kind: str, payload: Any) -> None:
        if kind == "health_ok":
            server, data = payload
            version = (data or {}).get("version") or "未知"
            self._set_busy(False)
            self._set_status(f"连接成功 · {server} · 服务端版本 {version}", OK)
        elif kind == "health_error":
            server, message = payload
            self._set_busy(False)
            self._set_status(f"无法连接 {server}：{message}", DANGER)
        elif kind == "register_ok":
            self._on_registered(*payload)
        elif kind == "register_error":
            self._set_busy(False)
            self._set_status(_describe_api_error(payload), DANGER)

    # ------------------------------------------------------------------ #
    # 动作
    # ------------------------------------------------------------------ #
    def _on_test(self) -> None:
        if self.busy:
            return
        server = normalize_server_url(self.server_var.get())
        if not server:
            self._set_status("请填写服务端地址，例如 http://192.168.1.10:8848", DANGER)
            return
        self._set_busy(True, f"正在连接 {server} …")
        self._spawn(self._work_health, server)

    def _on_register(self) -> None:
        if self.busy:
            return
        server = normalize_server_url(self.server_var.get())
        name = self.name_var.get().strip()
        if not server:
            self._set_status("请填写服务端地址，例如 http://192.168.1.10:8848", DANGER)
            return
        if not name:
            self._set_status("请填写显示名称（将显示在监控总览中）", DANGER)
            return

        fields = {
            "server": server,
            "name": name,
            "group": self.group_var.get().strip(),
            "owner": self.owner_var.get().strip(),
            "note": self.note_var.get().strip(),
            "key": self.key_var.get().strip(),
        }
        self._set_busy(True, "正在读取本机硬件信息并申请登记…")
        self._spawn(self._work_register, fields)

    def _on_reregister(self) -> None:
        confirmed = messagebox.askyesno(
            "重新登记",
            "重新登记会覆盖当前登记信息，并向服务端申请新的令牌。\n\n是否继续？",
            parent=self.root,
        )
        if not confirmed:
            return
        self.action = "reregister"
        self.result = False
        self._destroy()

    def _on_quit(self) -> None:
        if self.busy:
            # 弱确认：后台请求进行中，允许直接退出但避免误触
            if not messagebox.askyesno("退出登记", "登记请求仍在进行中，确定要关闭窗口吗？", parent=self.root):
                return
        self.action = "close"
        self.result = False
        self._destroy()

    def _destroy(self) -> None:
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    # ------------------------------------------------------------------ #
    # 后台实现
    # ------------------------------------------------------------------ #
    def _work_health(self, server: str) -> None:
        try:
            data = check_health(server, timeout=5.0)
        except ApiError as exc:
            self._queue.put(("health_error", (server, exc.message)))
        except requests.RequestException as exc:
            self._queue.put(("health_error", (server, _describe_network_error(exc))))
        except Exception as exc:  # noqa: BLE001
            self._queue.put(("health_error", (server, str(exc))))
        else:
            self._queue.put(("health_ok", (server, data)))

    def _work_register(self, fields: dict[str, str]) -> None:
        try:
            collector = Collector(logger=_log)
        except Exception as exc:  # noqa: BLE001 - 采集器初始化失败也要给出明确提示
            self._queue.put(("register_error", ApiError(0, "collector", f"初始化采集器失败：{exc}")))
            return

        try:
            host = collector.host_info()
        except Exception as exc:  # noqa: BLE001
            self._queue.put(("register_error", ApiError(0, "collector", f"读取本机硬件信息失败：{exc}")))
            return
        finally:
            collector.close()

        body: dict[str, Any] = {
            "agent_version": __version__,
            "display_name": fields["name"],
            "group": fields["group"],
            "owner": fields["owner"],
            "note": fields["note"],
            "host": host,
        }
        if fields["key"]:
            body["enrollment_key"] = fields["key"]

        try:
            data = register_host(fields["server"], body)
        except ApiError as exc:
            self._queue.put(("register_error", exc))
        except requests.RequestException as exc:
            self._queue.put(("register_error", ApiError(0, "network", _describe_network_error(exc))))
        except Exception as exc:  # noqa: BLE001
            self._queue.put(("register_error", ApiError(0, "unexpected", f"登记过程出现异常：{exc}")))
        else:
            self._queue.put(("register_ok", (fields, data)))

    def _on_registered(self, fields: dict[str, str], data: dict[str, Any]) -> None:
        self.config.server_url = fields["server"]
        self.config.agent_id = str(data.get("agent_id") or "")
        self.config.agent_token = str(data.get("agent_token") or "")
        self.config.display_name = fields["name"]
        self.config.group = fields["group"]
        self.config.owner = fields["owner"]
        self.config.note = fields["note"]
        self.config.enrolled_at = int(time.time())
        try:
            self.config.report_interval = clamp_interval(int(data.get("report_interval") or 5))
        except (TypeError, ValueError):
            self.config.report_interval = 5

        self._set_busy(False)
        try:
            path = self.config.save()
        except OSError as exc:
            _log.error("保存配置失败：%s", exc)
            self._set_status(f"登记成功，但配置保存失败：{exc}", DANGER)
            return

        _log.info("主机登记成功：agent_id=%s 配置文件=%s", self.config.agent_id, path)
        pending = str(data.get("status") or "").lower() == "pending"
        message = "登记成功，等待管理员审批后即可在总览中看到本机" if pending else "登记成功，正在启动上报…"
        self._set_status(message, OK)
        self.result = True
        self.root.after(1000, self._finish_success)

    def _finish_success(self) -> None:
        self.action = "close"
        self._destroy()


# --------------------------------------------------------------------------- #
# 辅助
# --------------------------------------------------------------------------- #
def _default_display_name() -> str:
    try:
        hostname = socket.gethostname().strip()
    except OSError:
        hostname = ""
    return (hostname or "HOST").upper()


def _describe_network_error(exc: Exception) -> str:
    text = str(exc)
    lowered = text.lower()
    if "timed out" in lowered or "timeout" in lowered:
        return "连接超时，请检查服务端地址与网络"
    if "refused" in lowered:
        return "连接被拒绝，服务端可能未启动"
    if "getaddrinfo" in lowered or "name or service not known" in lowered or "nodename" in lowered:
        return "无法解析服务端地址"
    return text


def _describe_api_error(error: ApiError) -> str:
    if error.status == 0:
        return f"登记失败：{error.message}"

    hint = ""
    payload = error.payload or {}
    for key in ("existing_hint", "hint"):
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            hint = f"（{value.strip()}）"
            break

    if error.code == "duplicate_host" or error.status == 409:
        return f"该主机已登记过{hint}，请联系管理员重置令牌，或修改显示名称后重试"
    if "enrollment" in error.code or "key" in error.code:
        return f"注册码校验失败：{error.message}，请向管理员确认"
    if error.status == 401:
        return f"认证失败：{error.message}"
    if error.status == 403:
        return f"无权登记：{error.message}"
    return f"登记失败（HTTP {error.status}）：{error.message}"
