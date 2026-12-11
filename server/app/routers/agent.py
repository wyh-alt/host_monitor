"""被控端接口：注册、上报、配置下发、注销。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from .. import db, security, store

router = APIRouter(prefix="/api/agent", tags=["agent"])


@router.post("/register", status_code=201)
def register(body: dict, request: Request, response: Response):
    try:
        result = store.register_host(body or {}, security.client_ip(request))
    except store.RegisterError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc
    response.status_code = 201
    store.add_audit(
        "agent:" + str((body or {}).get("host", {}).get("hostname", ""))[:40],
        "register", result["agent_id"], result["message"],
    )
    return result


@router.post("/report")
def report(body: dict, request: Request, host: dict = Depends(security.require_agent)):
    if str(body.get("agent_id") or "") not in ("", host["id"]):
        raise HTTPException(
            status_code=403,
            detail={"code": "agent_mismatch", "message": "令牌与 agent_id 不匹配"},
        )
    return store.save_report(host, body or {}, security.client_ip(request))


@router.post("/autorun")
def autorun(body: dict, host: dict = Depends(security.require_agent)):
    """autorun 运行时上报本机程序显存占用（可选集成，不影响 Agent 上报）。"""
    return store.save_autorun(host, body or {})


@router.get("/config")
def agent_config(host: dict = Depends(security.require_agent)):
    settings = store.get_settings()
    return {
        "report_interval": settings["report_interval_sec"],
        "collect_processes": True,
        "status": host["status"],
        "server_time": db.now(),
    }


@router.post("/unregister")
def unregister(host: dict = Depends(security.require_agent)):
    db.execute("UPDATE hosts SET token_hash = NULL, status = 'disabled' WHERE id = ?", (host["id"],))
    store.add_event(host["id"], "warn", "disabled", f"主机「{host['display_name']}」主动注销接入")
    return {"ok": True}
