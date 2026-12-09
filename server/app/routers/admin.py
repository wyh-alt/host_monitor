"""管理端接口：登录、主机审批、设置、API 密钥、审计。"""
from __future__ import annotations

import time
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response

from .. import config, db, security, store

public_router = APIRouter(prefix="/api/admin", tags=["admin"])
router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(security.require_admin)])

SERVER_START = int(time.time())


@public_router.post("/login")
def login(body: dict, request: Request, response: Response):
    ip = security.client_ip(request)
    if not security.login_allowed(ip):
        raise HTTPException(status_code=429, detail={"code": "rate_limited", "message": "尝试过于频繁，请 5 分钟后再试"})
    password = str((body or {}).get("password") or "")
    stored = security.get_setting("admin_password_hash")
    if not security.verify_password(password, stored):
        security.record_login_failure(ip)
        store.add_audit("anonymous", "login_failed", ip, "管理员登录失败")
        raise HTTPException(status_code=401, detail={"code": "bad_password", "message": "密码不正确"})
    token = security.create_session("admin")
    security.set_session_cookie(response, token)
    store.add_audit("admin", "login", ip, "管理员登录成功")
    return {
        "ok": True,
        "username": "admin",
        "must_change_password": bool(security.get_setting("must_change_password", False)),
    }


@public_router.post("/logout")
def logout(response: Response):
    security.clear_session_cookie(response)
    return {"ok": True}


@public_router.get("/session")
def session(request: Request):
    payload = security.verify_session(request.cookies.get(config.COOKIE_NAME))
    settings = store.get_settings()
    return {
        "authenticated": bool(payload),
        "username": "admin" if payload else None,
        "site_name": settings["site_name"],
        "must_change_password": bool(security.get_setting("must_change_password", False)),
        "version": config.VERSION,
    }


@router.post("/password")
def change_password(body: dict):
    current = str((body or {}).get("current") or "")
    new = str((body or {}).get("next") or "")
    if not security.verify_password(current, security.get_setting("admin_password_hash")):
        raise HTTPException(status_code=400, detail={"code": "bad_password", "message": "当前密码不正确"})
    if len(new) < 8:
        raise HTTPException(status_code=400, detail={"code": "weak_password", "message": "新密码至少 8 位"})
    security.set_admin_password(new)
    store.add_audit("admin", "change_password", "admin", "管理员修改了登录密码")
    return {"ok": True}


@router.get("/hosts")
def admin_hosts(status: str = "all"):
    return {"hosts": store.admin_hosts(status), "generated_at": db.now()}


@router.patch("/hosts/{host_id}")
def patch_host(host_id: str, body: dict):
    row = store.get_host_row(host_id)
    if row is None:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "主机不存在"})
    patch = body or {}
    updated = store.update_host(host_id, patch)
    changes = ", ".join(f"{k}={v}" for k, v in patch.items() if k in ("display_name", "group", "owner", "note", "status"))
    store.add_audit("admin", "update_host", row["display_name"], changes or "更新主机信息")
    if patch.get("status") == "approved":
        store.add_event(host_id, "info", "approved", f"主机「{row['display_name']}」已通过审批")
    return {"ok": True, "host": updated}


@router.post("/hosts/{host_id}/approve")
def approve_host(host_id: str):
    row = store.get_host_row(host_id)
    if row is None:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "主机不存在"})
    store.set_status(host_id, "approved")
    store.add_event(host_id, "info", "approved", f"主机「{row['display_name']}」已通过审批")
    store.add_audit("admin", "approve_host", row["display_name"])
    return {"ok": True}


@router.post("/hosts/{host_id}/disable")
def disable_host(host_id: str):
    row = store.get_host_row(host_id)
    if row is None:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "主机不存在"})
    store.set_status(host_id, "disabled")
    store.add_event(host_id, "warn", "disabled", f"主机「{row['display_name']}」已被禁用")
    store.add_audit("admin", "disable_host", row["display_name"])
    return {"ok": True}


@router.post("/hosts/{host_id}/enable")
def enable_host(host_id: str):
    row = store.get_host_row(host_id)
    if row is None:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "主机不存在"})
    store.set_status(host_id, "approved")
    store.add_event(host_id, "info", "approved", f"主机「{row['display_name']}」已启用")
    store.add_audit("admin", "enable_host", row["display_name"])
    return {"ok": True}


@router.post("/hosts/{host_id}/reset-token")
def reset_token(host_id: str):
    row = store.get_host_row(host_id)
    if row is None:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "主机不存在"})
    token = store.reset_agent_token(host_id)
    store.add_audit("admin", "reset_token", row["display_name"])
    return {
        "ok": True,
        "agent_token": token,
        "message": "令牌已重置，主机已转为待审批。请在被控端重新登记并再次审批。",
    }


@router.delete("/hosts/{host_id}")
def delete_host(host_id: str):
    row = store.get_host_row(host_id)
    if row is None:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "主机不存在"})
    name = row["display_name"]
    store.delete_host(host_id)
    store.add_audit("admin", "delete_host", name, "删除主机及其历史数据")
    store.add_event(None, "warn", "deleted", f"主机「{name}」已从台账删除")
    return {"ok": True}


@router.get("/settings")
def get_settings():
    return store.get_settings()


@router.put("/settings")
def put_settings(body: dict):
    updated = store.update_settings(body or {})
    changed = ", ".join(sorted((body or {}).keys()))
    store.add_audit("admin", "update_settings", "settings", changed[:400])
    return updated


@router.get("/api-keys")
def api_keys():
    return {"keys": store.list_api_keys()}


@router.post("/api-keys", status_code=201)
def create_api_key(body: dict):
    created = store.create_api_key(str((body or {}).get("name") or "未命名密钥"))
    store.add_audit("admin", "create_api_key", created["name"], created["prefix"])
    return created


@router.delete("/api-keys/{key_id}")
def delete_api_key(key_id: str):
    store.delete_api_key(key_id)
    store.add_audit("admin", "delete_api_key", key_id)
    return {"ok": True}


@router.get("/audit")
def audit(limit: int = 50):
    return {"logs": store.list_audit(limit)}


@router.get("/stats")
def stats():
    data = store.database_stats()
    data.update({
        "uptime": db.now() - SERVER_START,
        "server_time": db.now(),
        "version": config.VERSION,
        "build": config.BUILD,
        "port": config.PORT,
    })
    return data
