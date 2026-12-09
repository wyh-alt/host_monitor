"""Host Monitor 命令行客户端（零第三方依赖）。

用法示例：
    python tools/hwmctl.py overview
    python tools/hwmctl.py hosts --group 算法组
    python tools/hwmctl.py idle --min-free-gpu-mb 8192 --max-gpu-util 15
    python tools/hwmctl.py pick --json
    python tools/hwmctl.py host TRAIN-02
    python tools/hwmctl.py series TRAIN-02 --range 6h

认证：环境变量 HWM_SERVER / HWM_API_KEY，或参数 --server / --api-key。
未提供密钥时自动读取 server/data/agent-api-key.txt（仅限本机开发）。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SERVER = os.environ.get("HWM_SERVER", "http://127.0.0.1:8848")


# ------------------------------------------------------------------ 输出


def width(text: str) -> int:
    """终端显示宽度：CJK 字符按 2 列计算。"""
    total = 0
    for char in str(text):
        total += 2 if "\u4e00" <= char <= "\u9fff" or "\u3000" <= char <= "\u303f" else 1
    return total


def pad(text: object, size: int, align: str = "left") -> str:
    text = str(text)
    space = max(0, size - width(text))
    if align == "right":
        return " " * space + text
    return text + " " * space


def truncate(text: object, size: int) -> str:
    text = str(text)
    if width(text) <= size:
        return text
    out = ""
    for char in text:
        if width(out + char) > size - 1:
            break
        out += char
    return out + "…"


class C:
    dim = "\033[2m"
    bold = "\033[1m"
    red = "\033[31m"
    green = "\033[32m"
    yellow = "\033[33m"
    blue = "\033[36m"
    reset = "\033[0m"


def color(text: str, code: str, enabled: bool) -> str:
    return f"{code}{text}{C.reset}" if enabled else text


# ------------------------------------------------------------------ HTTP


def load_key() -> str:
    key = os.environ.get("HWM_API_KEY", "").strip()
    if key:
        return key
    path = ROOT / "server" / "data" / "agent-api-key.txt"
    if path.exists():
        match = re.search(r"Key：(\S+)", path.read_text(encoding="utf-8"))
        if match:
            return match.group(1)
    return ""


def api_get(server: str, path: str, key: str, params: dict | None = None) -> dict:
    query = ""
    if params:
        pairs = [f"{k}={urllib.parse.quote(str(v))}" for k, v in params.items() if v is not None]
        if pairs:
            query = "?" + "&".join(pairs)
    request = urllib.request.Request(
        f"{server.rstrip('/')}{path}{query}",
        headers={"X-Api-Key": key, "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        try:
            message = json.loads(body)["error"]["message"]
        except Exception:  # noqa: BLE001
            message = body[:200]
        raise SystemExit(f"请求失败（HTTP {exc.code}）：{message}") from exc
    except urllib.error.URLError as exc:
        raise SystemExit(f"无法连接监控服务 {server}：{exc.reason}") from exc


# ------------------------------------------------------------------ 展示


def pct(value) -> str:
    return "—" if value is None else f"{value:.0f}%"


def gb(value) -> str:
    if not value:
        return "0 GB"
    return f"{value / (1024 ** 3):.1f} GB"


def duration(seconds) -> str:
    if not seconds:
        return "—"
    days, rest = divmod(int(seconds), 86400)
    hours = rest // 3600
    if days:
        return f"{days}d {hours}h"
    return f"{hours}h"


def state_text(host: dict) -> str:
    if host.get("state") == "offline":
        return "离线"
    if host.get("busy"):
        return "繁忙"
    if host.get("idle"):
        return "空闲"
    return "在线"


def print_table(headers: list[str], rows: list[list[str]], aligns: list[str], enable_color: bool) -> None:
    widths = [max(width(h), *(width(r[i]) for r in rows)) if rows else width(h) for i, h in enumerate(headers)]
    line = "  ".join(pad(h, widths[i]) for i, h in enumerate(headers))
    print(color(line, C.dim, enable_color))
    print(color("─" * width(line), C.dim, enable_color))
    for row in rows:
        cells = []
        for i, cell in enumerate(row):
            cells.append(pad(truncate(cell, 34), widths[i], aligns[i]))
        print("  ".join(cells))


def cmd_overview(args, server: str, key: str) -> int:
    data = api_get(server, "/api/v1/fleet/overview", key)
    stats = data["stats"]
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0
    print(color("HOST MONITOR · 集群概览", C.bold, not args.no_color))
    print(
        f"在线 {stats['online']}/{stats['total']}   繁忙 {stats['busy']}   空闲 {stats['idle']}   "
        f"离线 {stats['offline']}   平均 CPU {pct(stats.get('cpu_avg'))}   空闲 GPU {stats['gpu_idle']}/{stats['gpu_total']}"
    )
    print()
    rows = []
    for host in sorted(data["hosts"], key=lambda h: (h["state"] != "online", -(h["cpu_percent"] or 0))):
        gpu_free = gb(host["gpu_free_mem"]) if host["gpu_count"] else "—"
        rows.append([
            host["display_name"], host["group"] or "—", state_text(host),
            pct(host["cpu_percent"]), pct(host["gpu_util"]), pct(host["mem_percent"]), gpu_free,
        ])
    print_table(
        ["主机", "分组", "状态", "CPU", "GPU", "内存", "GPU 可用"],
        rows, ["left", "left", "left", "right", "right", "right", "right"], not args.no_color,
    )
    return 0


def resolve_host(server: str, key: str, needle: str) -> dict:
    data = api_get(server, "/api/v1/fleet/hosts", key, {"status": "approved"})
    needle = needle.lower()
    for host in data["hosts"]:
        if needle in (host["id"].lower(), host["display_name"].lower(), host["hostname"].lower()):
            return host
    matches = [h for h in data["hosts"] if needle in h["display_name"].lower()]
    if len(matches) == 1:
        return matches[0]
    if not matches:
        raise SystemExit(f"未找到主机：{needle}")
    names = ", ".join(h["display_name"] for h in matches)
    raise SystemExit(f"匹配到多台主机：{names}，请使用更精确的名称或主机 ID")


def cmd_hosts(args, server: str, key: str) -> int:
    data = api_get(server, "/api/v1/fleet/hosts", key, {
        "status": args.status, "group": args.group, "tag": args.tag,
    })
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0
    rows = []
    for host in data["hosts"]:
        rows.append([
            host["display_name"], host["hostname"], host["group"] or "—", state_text(host),
            pct(host["cpu_percent"]), pct(host["gpu_util"]), pct(host["mem_percent"]),
            duration(host["uptime"]), host["ip"] or "—",
        ])
    print_table(
        ["主机", "主机名", "分组", "状态", "CPU", "GPU", "内存", "运行", "IP"],
        rows, ["left", "left", "left", "left", "right", "right", "right", "right", "left"],
        not args.no_color,
    )
    print(color(f"\n共 {data['count']} 台", C.dim, not args.no_color))
    return 0


def cmd_idle(args, server: str, key: str) -> int:
    params = {
        "require_gpu": "true" if args.require_gpu else "false",
        "min_free_gpu_mb": args.min_free_gpu_mb,
        "max_gpu_util": args.max_gpu_util,
        "max_cpu": args.max_cpu,
        "max_mem_pct": args.max_mem_pct,
        "group": args.group,
        "tag": args.tag,
        "limit": args.limit,
    }
    data = api_get(server, "/api/v1/fleet/idle", key, params)
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0 if data["candidates"] else 1
    criteria = data["criteria"]
    print(color(
        f"空闲候选（GPU ≤ {criteria['max_gpu_util']:.0f}% · 可用显存 ≥ {criteria['min_free_gpu_mb']} MB · "
        f"CPU ≤ {criteria['max_cpu']:.0f}%）", C.bold, not args.no_color))
    if not data["candidates"]:
        print(color("没有满足条件的主机，可放宽阈值后重试。", C.yellow, not args.no_color))
        return 1
    rows = []
    for index, cand in enumerate(data["candidates"], start=1):
        gpu = cand["gpus"][0] if cand["gpus"] else None
        rows.append([
            str(index), cand["display_name"], cand["group"] or "—", f"{cand['score']:.2f}",
            pct(cand["cpu_percent"]),
            f"GPU{gpu['index']} {pct(gpu['util'])}" if gpu else "无 GPU",
            gb(gpu["free_mem"]) if gpu else "—",
            cand["reasons"][0],
        ])
    print_table(
        ["#", "主机", "分组", "评分", "CPU", "GPU", "可用显存", "判定"],
        rows, ["right", "left", "left", "right", "right", "left", "right", "left"],
        not args.no_color,
    )
    return 0


def cmd_pick(args, server: str, key: str) -> int:
    params = {
        "require_gpu": "true" if args.require_gpu else "false",
        "min_free_gpu_mb": args.min_free_gpu_mb,
        "max_gpu_util": args.max_gpu_util,
        "max_cpu": args.max_cpu,
        "max_mem_pct": args.max_mem_pct,
        "group": args.group,
        "limit": 1,
    }
    data = api_get(server, "/api/v1/fleet/idle", key, params)
    if not data["candidates"]:
        print("没有可用的空闲主机", file=sys.stderr)
        return 1
    best = data["candidates"][0]
    if args.json:
        print(json.dumps(best, ensure_ascii=False, indent=2))
    else:
        gpu = best["gpus"][0] if best["gpus"] else None
        print(f"{best['display_name']}\t{best['host_id']}\t{gpu['index'] if gpu else '-'}\t{best['score']:.2f}")
    return 0


def cmd_host(args, server: str, key: str) -> int:
    host = resolve_host(server, key, args.name)
    data = api_get(server, f"/api/v1/hosts/{host['id']}", key)
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0
    info = data["host"]
    latest = data.get("latest") or {}
    print(color(info["display_name"], C.bold, not args.no_color), end="  ")
    print(f"{state_text(info)} · {info['group'] or '未分组'} · {info['ip'] or '—'}")
    print(f"CPU {pct(info['cpu_percent'])}   内存 {pct(info['mem_percent'])}   "
          f"GPU {pct(info['gpu_util'])}   运行 {duration(info['uptime'])}")
    print(f"处理器 {info.get('hostname', '')} / {len(info.get('gpus') or [])} 张显卡")
    for gpu in info.get("gpus") or []:
        print(f"  GPU{gpu['index']}  {gpu['name']}  利用率 {pct(gpu['util'])}  "
              f"显存 {gb(gpu['mem_used'])} / {gb(gpu['mem_total'])}  温度 {gpu['temp'] or '—'}°C")
    print()
    print(color("Top 进程", C.dim, not args.no_color))
    rows = [[str(p["pid"]), truncate(p["name"], 28), f"{p['cpu']:.1f}%", gb(p["mem"])]
            for p in (data.get("processes") or [])[:10]]
    print_table(["PID", "进程", "CPU", "内存"], rows, ["right", "left", "right", "right"], not args.no_color)
    if latest.get("system"):
        print(color(f"\n进程总数 {latest['system'].get('process_count')} · "
                    f"线程 {latest['system'].get('thread_count')}", C.dim, not args.no_color))
    return 0


def cmd_series(args, server: str, key: str) -> int:
    host = resolve_host(server, key, args.name)
    data = api_get(server, f"/api/v1/hosts/{host['id']}/series", key, {"range": args.range})
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0
    points = data["points"]
    print(f"{host['display_name']} · 最近 {args.range} · 步长 {data['step']}s · {len(points)} 点")
    if not points:
        print("暂无样本")
        return 0
    values = [p["cpu"] for p in points]
    max_value = max(values) or 1
    blocks = "▁▂▃▄▅▆▇█"
    line = "".join(blocks[min(7, int(value / max_value * 7))] for value in values[-80:])
    print(f"CPU  {line}")
    print(f"     峰值 {max_value:.0f}%  均值 {sum(values)/len(values):.0f}%")
    if any(p["gpu"] is not None for p in points):
        gpu_values = [p["gpu"] or 0 for p in points]
        max_gpu = max(gpu_values) or 1
        line = "".join(blocks[min(7, int(value / max_gpu * 7))] for value in gpu_values[-80:])
        print(f"GPU  {line}")
        print(f"     峰值 {max_gpu:.0f}%  均值 {sum(gpu_values)/len(gpu_values):.0f}%")
    return 0


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--server", default=DEFAULT_SERVER, help="监控服务地址")
    common.add_argument("--api-key", default=None, help="只读 API Key")
    common.add_argument("--json", action="store_true", help="输出原始 JSON")
    common.add_argument("--no-color", action="store_true", help="禁用颜色")

    parser = argparse.ArgumentParser(description="Host Monitor 命令行客户端", parents=[common])
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("overview", parents=[common], help="集群概览")

    hosts = sub.add_parser("hosts", parents=[common], help="主机列表")
    hosts.add_argument("--status", default="approved", choices=["approved", "online", "offline", "all"])
    hosts.add_argument("--group", default=None)
    hosts.add_argument("--tag", default=None)

    idle = sub.add_parser("idle", parents=[common], help="查找空闲 GPU 主机")
    idle.add_argument("--min-free-gpu-mb", type=int, default=2048)
    idle.add_argument("--max-gpu-util", type=float, default=20)
    idle.add_argument("--max-cpu", type=float, default=80)
    idle.add_argument("--max-mem-pct", type=float, default=85)
    idle.add_argument("--require-gpu", dest="require_gpu", action="store_true", default=True)
    idle.add_argument("--no-require-gpu", dest="require_gpu", action="store_false")
    idle.add_argument("--group", default=None)
    idle.add_argument("--tag", default=None)
    idle.add_argument("--limit", type=int, default=5)

    pick = sub.add_parser("pick", parents=[common], help="挑选一台最空闲的主机（脚本用）")
    pick.add_argument("--min-free-gpu-mb", type=int, default=4096)
    pick.add_argument("--max-gpu-util", type=float, default=20)
    pick.add_argument("--max-cpu", type=float, default=80)
    pick.add_argument("--max-mem-pct", type=float, default=85)
    pick.add_argument("--require-gpu", dest="require_gpu", action="store_true", default=True)
    pick.add_argument("--no-require-gpu", dest="require_gpu", action="store_false")
    pick.add_argument("--group", default=None)

    host = sub.add_parser("host", parents=[common], help="单机详情")
    host.add_argument("name", help="主机显示名、主机名或 ID")

    series = sub.add_parser("series", parents=[common], help="单机时序")
    series.add_argument("name", help="主机显示名、主机名或 ID")
    series.add_argument("--range", default="1h", choices=["1h", "6h", "24h", "7d"])
    return parser


def main() -> int:
    args = build_parser().parse_args()
    server = args.server.rstrip("/")
    key = args.api_key or load_key()
    if not key:
        print("缺少 API Key：设置 HWM_API_KEY 或使用 --api-key", file=sys.stderr)
        return 2
    handlers = {
        "overview": cmd_overview, "hosts": cmd_hosts, "idle": cmd_idle,
        "pick": cmd_pick, "host": cmd_host, "series": cmd_series,
    }
    return handlers[args.command](args, server, key)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
