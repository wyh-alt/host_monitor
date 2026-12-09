"""Web 监控端只读接口。"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from .. import config, db, store

router = APIRouter(prefix="/api", tags=["web"])


@router.get("/overview")
def overview():
    return store.build_overview()


@router.get("/hosts")
def hosts(
    status: str = Query("approved"),
    group: Optional[str] = None,
    q: Optional[str] = None,
    sort: str = Query("name"),
    order: str = Query("asc"),
):
    settings = store.get_settings()
    sparks = store._sparklines(settings)
    result = []
    for row in store.list_host_rows(status):
        summary = store.summarize(row, store._snapshot_for(row["id"]), settings, spark=sparks.get(row["id"]))
        if group and summary["group"] != group:
            continue
        if q:
            needle = q.lower()
            haystack = " ".join([
                summary["display_name"], summary["hostname"], summary["group"],
                summary["owner"], " ".join(summary["tags"]), summary["ip"],
            ]).lower()
            if needle not in haystack:
                continue
        result.append(summary)

    key_map = {
        "name": lambda h: h["display_name"].lower(),
        "cpu": lambda h: h["cpu"]["percent"] or -1,
        "gpu": lambda h: h["gpu_util"] if h["gpu_util"] is not None else -1,
        "mem": lambda h: h["memory"]["percent"] or -1,
        "state": lambda h: 0 if h["state"] == "online" else 1,
    }
    result.sort(key=key_map.get(sort, key_map["name"]), reverse=(order == "desc"))
    return {"hosts": result, "generated_at": db.now()}


@router.get("/hosts/{host_id}")
def host_detail(host_id: str):
    detail = store.host_detail(host_id)
    if detail is None:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "主机不存在"})
    return detail


@router.get("/hosts/{host_id}/series")
def host_series(host_id: str, range: str = Query("1h")):
    if store.get_host_row(host_id) is None:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "主机不存在"})
    return store.get_series(host_id, range)


@router.get("/hosts/{host_id}/processes")
def host_processes(host_id: str, limit: int = 20, sort: str = "cpu", group: str = "process"):
    if store.get_host_row(host_id) is None:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "主机不存在"})
    return store.get_processes(host_id, limit=limit, sort=sort, group_by=group)


@router.get("/hosts/{host_id}/memory-breakdown")
def memory_breakdown(host_id: str):
    data = store.get_memory_breakdown(host_id)
    if not data:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "主机不存在"})
    return data


@router.get("/fleet/series")
def fleet_series(
    range: str = Query("1h"),
    metric: str = Query("cpu"),
    host_ids: Optional[str] = None,
):
    ids = [h.strip() for h in host_ids.split(",") if h.strip()] if host_ids else None
    return store.get_fleet_series(range, metric, ids)


@router.get("/events")
def events(limit: int = 30, host_id: Optional[str] = None):
    return {"events": store.list_events(limit, host_id)}


@router.get("/meta")
def meta():
    settings = store.get_settings()
    return {
        "version": config.VERSION,
        "site_name": settings["site_name"],
        "time": db.now(),
        "features": ["fleet", "gpu", "processes", "series", "admin"],
    }
