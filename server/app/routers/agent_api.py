"""Agent 只读 API：面向脚本与 AI Agent 的稳定接口。"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from .. import config, db, security, store

router = APIRouter(prefix="/api/v1", tags=["agent-api"],
                   dependencies=[Depends(security.require_api_key)])

TOOLS = [
    {
        "name": "fleet_overview",
        "method": "GET",
        "path": "/api/v1/fleet/overview",
        "description": "查看全部在线主机的汇总负载、统计口径与主机列表，用于快速判断整队繁忙程度。",
        "params": [],
    },
    {
        "name": "list_hosts",
        "method": "GET",
        "path": "/api/v1/fleet/hosts",
        "description": "按状态/分组/标签列出主机及其 CPU、内存、GPU 最新指标。",
        "params": ["status", "group", "tag"],
    },
    {
        "name": "find_idle_gpu",
        "method": "GET",
        "path": "/api/v1/fleet/idle",
        "description": "按空闲程度排序返回可下发任务的主机与 GPU 候选，含评分与判定理由。",
        "params": ["require_gpu", "min_free_gpu_mb", "max_gpu_util", "max_cpu",
                   "max_mem_pct", "group", "tag", "limit"],
    },
    {
        "name": "host_detail",
        "method": "GET",
        "path": "/api/v1/hosts/{id}",
        "description": "单台主机的完整最新指标、GPU/磁盘明细与进程列表。",
        "params": ["id"],
    },
    {
        "name": "host_series",
        "method": "GET",
        "path": "/api/v1/hosts/{id}/series",
        "description": "单台主机最近 1 小时 / 6 小时 / 24 小时 / 7 天的时序负载。",
        "params": ["id", "range"],
    },
    {
        "name": "host_processes",
        "method": "GET",
        "path": "/api/v1/hosts/{id}/processes",
        "description": "单台主机最近的进程快照，可按 CPU 或内存排序。",
        "params": ["id", "limit", "sort"],
    },
]

USAGE = (
    "在请求头携带 X-Api-Key。典型流程：先调用 find_idle_gpu 找到空闲 GPU 主机，"
    "再用 host_detail 复核，最后把任务下发给该主机。"
)


def _slim(host: dict) -> dict:
    return {
        "id": host["id"],
        "display_name": host["display_name"],
        "hostname": host["hostname"],
        "group": host["group"],
        "owner": host["owner"],
        "tags": host["tags"],
        "state": host["state"],
        "busy": host["busy"],
        "idle": host["idle"],
        "cpu_percent": host["cpu"]["percent"],
        "mem_percent": host["memory"]["percent"],
        "mem_total": host["memory"]["total"],
        "gpu_util": host["gpu_util"],
        "gpu_free_mem": host["gpu_free_mem"],
        "gpu_count": len(host["gpus"]),
        "gpu_mem_percent": host["gpu_mem_percent"],
        "uptime": host["uptime"],
        "last_seen": host["last_seen"],
        "ip": host["ip"],
        "gpus": host["gpus"],
    }


@router.get("/meta")
def meta(request: Request):
    return {
        "name": "Host Monitor Agent API",
        "version": config.VERSION,
        "base_url": str(request.base_url).rstrip("/"),
        "auth": "请求头 X-Api-Key（或 Authorization: Bearer）",
        "usage": USAGE,
        "tools": TOOLS,
    }


@router.get("/fleet/overview")
def fleet_overview():
    overview = store.build_overview()
    return {
        "generated_at": overview["generated_at"],
        "stats": overview["stats"],
        "hosts": [_slim(h) for h in overview["hosts"]],
    }


@router.get("/fleet/hosts")
def fleet_hosts(status: str = "approved", group: Optional[str] = None,
                tag: Optional[str] = None):
    overview = store.build_overview()
    hosts = []
    for host in overview["hosts"]:
        if status == "online" and host["state"] != "online":
            continue
        if status == "offline" and host["state"] != "offline":
            continue
        if group and host["group"] != group:
            continue
        if tag and tag not in (host["tags"] or []):
            continue
        hosts.append(_slim(host))
    return {"generated_at": overview["generated_at"], "count": len(hosts), "hosts": hosts}


@router.get("/fleet/idle")
def fleet_idle(
    require_gpu: bool = True,
    min_free_gpu_mb: int = Query(2048, ge=0, le=1024 * 256),
    max_gpu_util: float = Query(20, ge=0, le=100),
    max_cpu: float = Query(80, ge=0, le=100),
    max_mem_pct: float = Query(85, ge=0, le=100),
    group: Optional[str] = None,
    tag: Optional[str] = None,
    limit: int = Query(5, ge=1, le=50),
):
    return store.find_idle_hosts({
        "require_gpu": require_gpu,
        "min_free_gpu_mb": min_free_gpu_mb,
        "max_gpu_util": max_gpu_util,
        "max_cpu": max_cpu,
        "max_mem_pct": max_mem_pct,
        "group": group,
        "tag": tag,
        "limit": limit,
    })


@router.get("/hosts/{host_id}")
def host_detail(host_id: str):
    detail = store.host_detail(host_id)
    if detail is None:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "主机不存在"})
    return {
        "host": _slim(detail["summary"]),
        "latest": detail["latest"],
        "processes": detail["processes"],
        "gpu_processes": detail["gpu_processes"],
    }


@router.get("/hosts/{host_id}/series")
def host_series(host_id: str, range: str = "1h"):
    if store.get_host_row(host_id) is None:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "主机不存在"})
    return store.get_series(host_id, range)


@router.get("/hosts/{host_id}/processes")
def host_processes(host_id: str, limit: int = 20, sort: str = "cpu"):
    if store.get_host_row(host_id) is None:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "主机不存在"})
    return store.get_processes(host_id, limit=limit, sort=sort)


@router.get("/health")
def api_health():
    return {"ok": True, "time": db.now(), "version": config.VERSION}
