"""Host Monitor MCP Server（stdio，零第三方依赖）。

把监控平台以 MCP 工具暴露给 AI Agent：
    fleet_overview / list_hosts / find_idle_host / host_detail / host_series

配置（DSH、Claude Desktop、Cursor 等）：
{
  "mcpServers": {
    "host-monitor": {
      "command": "python",
      "args": ["C:/path/to/tools/hwm_mcp.py"],
      "env": {
        "HWM_SERVER": "http://192.168.1.10:8848",
        "HWM_API_KEY": "hwm_xxx"
      }
    }
  }
}

协议：JSON-RPC 2.0 over stdio，MCP 2024-11-05。
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SERVER = os.environ.get("HWM_SERVER", "http://127.0.0.1:8848").rstrip("/")
PROTOCOL_VERSION = "2024-11-05"
SERVER_NAME = "host-monitor"
SERVER_VERSION = "1.0.0"


def api_key() -> str:
    key = os.environ.get("HWM_API_KEY", "").strip()
    if key:
        return key
    path = ROOT / "server" / "data" / "agent-api-key.txt"
    if path.exists():
        match = re.search(r"Key：(\S+)", path.read_text(encoding="utf-8"))
        if match:
            return match.group(1)
    return ""


def api_get(path: str, params: dict | None = None) -> dict:
    key = api_key()
    if not key:
        raise RuntimeError("未配置 HWM_API_KEY，无法调用监控 API")
    query = ""
    if params:
        pairs = [f"{k}={urllib.parse.quote(str(v))}" for k, v in params.items() if v is not None and v != ""]
        if pairs:
            query = "?" + "&".join(pairs)
    request = urllib.request.Request(
        f"{SERVER}{path}{query}",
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
        raise RuntimeError(f"监控 API 返回 {exc.code}：{message}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"无法连接监控服务 {SERVER}：{exc.reason}") from exc


TOOLS = [
    {
        "name": "fleet_overview",
        "description": "查看整个集群的实时概览：在线/繁忙/空闲主机数、GPU 统计、每台主机的 CPU/内存/GPU 负载。适合先判断整体繁忙程度。",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "list_hosts",
        "description": "列出已登记主机及其最新指标，可按在线状态、分组、标签过滤。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "status": {
                    "type": "string",
                    "enum": ["approved", "online", "offline"],
                    "description": "默认 approved（全部已审批主机），online 仅在线",
                },
                "group": {"type": "string", "description": "按分组过滤，如「算法组」"},
                "tag": {"type": "string", "description": "按标签过滤"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "find_idle_host",
        "description": "查找可下发任务的空闲主机，按空闲评分从高到低返回候选与 GPU 明细。用于选择一个空闲 GPU 的工作站执行任务。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "require_gpu": {"type": "boolean", "default": True, "description": "是否必须带 GPU"},
                "min_free_gpu_mb": {"type": "integer", "default": 4096, "description": "所需最小可用显存（MB）"},
                "max_gpu_util": {"type": "number", "default": 20, "description": "允许的最大 GPU 利用率（%）"},
                "max_cpu": {"type": "number", "default": 80, "description": "允许的最大 CPU 占用（%）"},
                "max_mem_pct": {"type": "number", "default": 85, "description": "允许的最大内存占用（%）"},
                "group": {"type": "string", "description": "限定分组"},
                "limit": {"type": "integer", "default": 5, "description": "返回候选数量上限"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "host_detail",
        "description": "获取单台主机的完整信息：硬件配置、GPU/磁盘明细、最新负载、Top 进程与 GPU 进程占用。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "id": {"type": "string", "description": "主机 ID，可先用 list_hosts 获取"},
            },
            "required": ["id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "host_series",
        "description": "获取单台主机最近一段时间的 CPU/GPU/内存/网络/磁盘时序，用于判断负载趋势。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "id": {"type": "string", "description": "主机 ID"},
                "range": {"type": "string", "enum": ["1h", "6h", "24h", "7d"], "default": "1h"},
            },
            "required": ["id"],
            "additionalProperties": False,
        },
    },
]


def call_tool(name: str, arguments: dict) -> str:
    if name == "fleet_overview":
        data = api_get("/api/v1/fleet/overview")
        stats = data["stats"]
        summary = (
            f"在线 {stats['online']}/{stats['total']} 台，繁忙 {stats['busy']}，空闲 {stats['idle']}，"
            f"空闲 GPU {stats['gpu_idle']}/{stats['gpu_total']}，平均 CPU {stats.get('cpu_avg')}%。\n"
        )
        return summary + json.dumps(data, ensure_ascii=False, indent=2)

    if name == "list_hosts":
        data = api_get("/api/v1/fleet/hosts", {
            "status": arguments.get("status", "approved"),
            "group": arguments.get("group"),
            "tag": arguments.get("tag"),
        })
        return f"共 {data['count']} 台主机。\n" + json.dumps(data, ensure_ascii=False, indent=2)

    if name == "find_idle_host":
        data = api_get("/api/v1/fleet/idle", {
            "require_gpu": "true" if arguments.get("require_gpu", True) else "false",
            "min_free_gpu_mb": arguments.get("min_free_gpu_mb", 4096),
            "max_gpu_util": arguments.get("max_gpu_util", 20),
            "max_cpu": arguments.get("max_cpu", 80),
            "max_mem_pct": arguments.get("max_mem_pct", 85),
            "group": arguments.get("group"),
            "limit": arguments.get("limit", 5),
        })
        if not data["candidates"]:
            return "没有满足条件的空闲主机。可适当放宽 max_gpu_util 或 min_free_gpu_mb 后重试。"
        best = data["candidates"][0]
        head = (
            f"推荐主机：{best['display_name']}（ID {best['host_id']}，评分 {best['score']:.2f}）。"
            f"理由：{'；'.join(best['reasons'])}。\n"
        )
        return head + json.dumps(data, ensure_ascii=False, indent=2)

    if name == "host_detail":
        host_id = arguments.get("id")
        if not host_id:
            raise RuntimeError("缺少参数 id")
        data = api_get(f"/api/v1/hosts/{urllib.parse.quote(str(host_id))}")
        return json.dumps(data, ensure_ascii=False, indent=2)

    if name == "host_series":
        host_id = arguments.get("id")
        if not host_id:
            raise RuntimeError("缺少参数 id")
        data = api_get(
            f"/api/v1/hosts/{urllib.parse.quote(str(host_id))}/series",
            {"range": arguments.get("range", "1h")},
        )
        return json.dumps(data, ensure_ascii=False, indent=2)

    raise RuntimeError(f"未知工具：{name}")


def reply(request_id, result=None, error=None) -> None:
    payload = {"jsonrpc": "2.0", "id": request_id}
    if error is not None:
        payload["error"] = error
    else:
        payload["result"] = result
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def handle(message: dict) -> None:
    method = message.get("method", "")
    request_id = message.get("id")
    params = message.get("params") or {}

    if method == "initialize":
        reply(request_id, {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
            "instructions": (
                "Host Monitor 提供局域网主机的实时硬件状态。需要给某台机器下发任务时，"
                "先调用 find_idle_host 找到空闲 GPU 主机，再用 host_detail 复核。"
            ),
        })
        return
    if method in ("notifications/initialized", "initialized"):
        return
    if method == "ping":
        reply(request_id, {})
        return
    if method == "tools/list":
        reply(request_id, {"tools": TOOLS})
        return
    if method == "tools/call":
        name = params.get("name", "")
        arguments = params.get("arguments") or {}
        try:
            text = call_tool(name, arguments)
            reply(request_id, {"content": [{"type": "text", "text": text}], "isError": False})
        except Exception as exc:  # noqa: BLE001
            reply(request_id, {
                "content": [{"type": "text", "text": f"调用失败：{exc}"}],
                "isError": True,
            })
        return
    if request_id is not None:
        reply(request_id, error={"code": -32601, "message": f"不支持的方法：{method}"})


def main() -> int:
    if os.environ.get("HWM_DEBUG"):
        print(f"[hwm-mcp] server={SERVER}", file=sys.stderr)
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            print(f"[hwm-mcp] 非法 JSON：{line[:120]}", file=sys.stderr)
            continue
        try:
            handle(message)
        except Exception as exc:  # noqa: BLE001
            print(f"[hwm-mcp] 处理失败：{exc}", file=sys.stderr)
            if message.get("id") is not None:
                reply(message["id"], error={"code": -32603, "message": str(exc)})
    return 0


if __name__ == "__main__":
    sys.exit(main())
