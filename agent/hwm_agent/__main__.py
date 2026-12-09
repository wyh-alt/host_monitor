"""命令行入口。

```
hwm-agent.exe --tray                 # 默认：托盘 + 上报（无配置时先弹登记窗口）
hwm-agent.exe --register             # 强制打开登记窗口
hwm-agent.exe --register --server http://192.168.1.10:8848
hwm-agent.exe --headless --once      # 自检：打印一次 JSON 后退出
hwm-agent.exe --headless             # 无托盘持续采集（已登记时同时上报）
hwm-agent.exe --version
```
"""

from __future__ import annotations

import argparse
import logging
import sys

from . import APP_NAME, __version__
from .app import AgentApp
from .client import normalize_server_url
from .config import AgentConfig, default_server_url
from .logging_setup import setup_logging
from .winutil import SingleInstance, enable_dpi_awareness, notify_existing_instance


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="hwm-agent",
        description=f"{APP_NAME} · Windows 被控端 Agent",
    )
    parser.add_argument("--tray", action="store_true", help="以系统托盘方式运行（默认行为）")
    parser.add_argument("--headless", action="store_true", help="无托盘后台运行，并按周期输出采集数据")
    parser.add_argument("--once", action="store_true", help="配合 --headless：采集一次，打印 JSON 后退出")
    parser.add_argument("--register", action="store_true", help="强制打开主机登记窗口")
    parser.add_argument("--server", metavar="URL", help="预填服务端地址，例如 http://192.168.1.10:8848")
    parser.add_argument("--version", action="store_true", help="输出版本号后退出")
    parser.add_argument("--debug", action="store_true", help="输出 DEBUG 级别日志")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.version:
        return _print_version()

    enable_dpi_awareness()
    logger = setup_logging(level=logging.DEBUG if args.debug else logging.INFO)
    mode = "headless" if args.headless else "tray"
    logger.info("启动 %s v%s（模式：%s，参数：%s）", APP_NAME, __version__, mode, " ".join(argv or sys.argv[1:]))

    try:
        if args.headless:
            return _run_headless(args, logger)
        return _run_tray(args, logger)
    except Exception:  # noqa: BLE001 - 顶层兜底，保证日志里有完整堆栈
        logger.exception("未捕获异常，程序退出")
        return 1
    finally:
        logging.shutdown()


# --------------------------------------------------------------------------- #
# 托盘模式
# --------------------------------------------------------------------------- #
def _run_tray(args: argparse.Namespace, logger: logging.Logger) -> int:
    instance = SingleInstance()
    if instance.already_running:
        # 已有实例：--register 让当前实例弹出登记窗口，否则只提示"已在运行"
        command = "register" if args.register else "notify"
        logger.info("已有实例在运行，发送命令 %s 后退出", command)
        notify_existing_instance(command)
        instance.release()
        return 0

    config = _load_config(args.server)
    app = AgentApp(config, server_hint=args.server, logger=logger)
    try:
        force = bool(args.register)
        if not config.is_enrolled or force:
            enrolled = app.ensure_registered(force=force)
            if not enrolled and not config.is_enrolled:
                logger.info("未完成主机登记，退出")
                return 0
        return app.run()
    finally:
        instance.release()


# --------------------------------------------------------------------------- #
# 无托盘模式
# --------------------------------------------------------------------------- #
def _run_headless(args: argparse.Namespace, logger: logging.Logger) -> int:
    config = _load_config(args.server)
    app = AgentApp(config, server_hint=args.server, logger=logger)
    return app.run_headless(once=args.once)


# --------------------------------------------------------------------------- #
# 其他
# --------------------------------------------------------------------------- #
def _load_config(server_hint: str | None) -> AgentConfig:
    config = AgentConfig.load() or AgentConfig()

    if not config.is_enrolled:
        # 未登记时按「命令行 > 安装参数 > 本机默认」预填服务端地址
        hint = normalize_server_url(server_hint or "")
        config.server_url = hint or default_server_url()
    return config


def _print_version() -> int:
    text = f"hwm-agent {__version__}"
    stream = sys.stdout
    if stream is not None:
        try:
            print(text, flush=True)
            return 0
        except (OSError, ValueError):
            pass

    # windowed exe 且没有可用的标准输出：退化为系统提示框，保证 --version 有可观测结果
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, text, "主机监控 Agent", 0x00000040)
    except Exception:  # noqa: BLE001
        pass
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
