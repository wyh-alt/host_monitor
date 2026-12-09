"""认证与安全：口令哈希、会话 Cookie、Agent 令牌、API Key。"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from typing import Any, Optional

from fastapi import HTTPException, Request, status

from . import config, db

# ---------------------------------------------------------------- 基础工具


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def new_secret(nbytes: int = 32) -> str:
    return secrets.token_hex(nbytes)


def constant_eq(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt$16384$8$1${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str | None) -> bool:
    if not stored:
        return False
    try:
        scheme, n, r, p, salt_hex, digest_hex = stored.split("$")
        if scheme != "scrypt":
            return False
        digest = hashlib.scrypt(
            password.encode("utf-8"),
            salt=bytes.fromhex(salt_hex),
            n=int(n), r=int(r), p=int(p), dklen=32,
        )
        return hmac.compare_digest(digest.hex(), digest_hex)
    except (ValueError, TypeError):
        return False


# ---------------------------------------------------------------- 设置读取


def get_setting(key: str, default: Any = None) -> Any:
    row = db.query_one("SELECT value FROM settings WHERE key = ?", (key,))
    if row is None:
        return default
    try:
        return json.loads(row["value"])
    except json.JSONDecodeError:
        return default


def set_setting(key: str, value: Any) -> None:
    db.execute(
        "INSERT INTO settings (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, json.dumps(value, ensure_ascii=False)),
    )


def session_secret() -> str:
    secret = get_setting("session_secret")
    if not secret:
        secret = new_secret(32)
        set_setting("session_secret", secret)
    return secret


# ---------------------------------------------------------------- 会话


def create_session(username: str = "admin") -> str:
    payload = {
        "u": username,
        "exp": int(time.time()) + config.SESSION_TTL,
        "n": new_secret(8),
    }
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    body = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac.new(session_secret().encode("utf-8"), body.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{body}.{sig}"


def verify_session(token: str | None) -> Optional[dict]:
    if not token or "." not in token:
        return None
    body, sig = token.rsplit(".", 1)
    expected = hmac.new(session_secret().encode("utf-8"), body.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        padded = body + "=" * (-len(body) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")))
    except (ValueError, json.JSONDecodeError):
        return None
    if int(payload.get("exp", 0)) < int(time.time()):
        return None
    return payload


def set_session_cookie(response, token: str) -> None:
    response.set_cookie(
        key=config.COOKIE_NAME,
        value=token,
        max_age=config.SESSION_TTL,
        httponly=True,
        samesite="lax",
        path="/",
    )


def clear_session_cookie(response) -> None:
    response.delete_cookie(config.COOKIE_NAME, path="/")


# ---------------------------------------------------------------- 初始化口令与密钥


def init_credentials() -> None:
    """首次启动生成管理员口令与默认只读 API Key，写入 data/ 便于运维读取。"""
    config.ensure_dirs()
    if not get_setting("admin_password_hash"):
        password = "hwm-" + secrets.token_urlsafe(9)
        set_setting("admin_password_hash", hash_password(password))
        set_setting("must_change_password", True)
        config.PASSWORD_FILE.write_text(
            f"管理员账号：admin\n初始密码：{password}\n"
            f"登录地址：http://<服务器IP>:{config.PORT}/admin\n"
            "首次登录后请在「系统设置」中修改密码，本文件可删除。\n",
            encoding="utf-8",
        )

    if db.scalar("SELECT COUNT(*) FROM api_keys", default=0) == 0:
        raw = "hwm_" + secrets.token_hex(20)
        db.execute(
            "INSERT INTO api_keys (id, name, key_hash, prefix, created_at, enabled) VALUES (?,?,?,?,?,1)",
            (new_secret(8), "默认只读密钥", sha256_hex(raw), raw[:12], db.now()),
        )
        config.API_KEY_FILE.write_text(
            f"Agent 只读 API Key：{raw}\n"
            f"用法：curl -H \"X-Api-Key: {raw}\" http://<服务器IP>:{config.PORT}/api/v1/fleet/idle\n"
            "可在管理端「API 密钥」中吊销并重建，本文件可删除。\n",
            encoding="utf-8",
        )


def set_admin_password(password: str) -> None:
    set_setting("admin_password_hash", hash_password(password))
    set_setting("must_change_password", False)
    try:
        config.PASSWORD_FILE.unlink(missing_ok=True)
    except OSError:
        pass


# ---------------------------------------------------------------- FastAPI 依赖


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else ""


def require_admin(request: Request) -> dict:
    payload = verify_session(request.cookies.get(config.COOKIE_NAME))
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "unauthorized", "message": "登录已失效，请重新登录"},
        )
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        if request.headers.get("x-requested-with") != "hwm":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "csrf", "message": "缺少请求标识，操作被拒绝"},
            )
    return payload


def require_agent(request: Request) -> dict:
    token = request.headers.get("x-agent-token", "").strip()
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "missing_token", "message": "缺少被控端令牌"},
        )
    row = db.query_one("SELECT * FROM hosts WHERE token_hash = ?", (sha256_hex(token),))
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "invalid_token", "message": "被控端令牌无效或已被重置，请重新登记"},
        )
    if row["token_prefix"] and not token.startswith(row["token_prefix"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "invalid_token", "message": "被控端令牌无效"},
        )
    return dict(row)


def require_api_key(request: Request) -> dict:
    if not get_setting("agent_api_enabled", True):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "api_disabled", "message": "Agent API 已在管理端关闭"},
        )
    key = request.headers.get("x-api-key", "").strip()
    if not key:
        auth = request.headers.get("authorization", "")
        if auth.lower().startswith("bearer "):
            key = auth[7:].strip()
    if not key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "missing_api_key", "message": "缺少 X-Api-Key 请求头"},
        )
    row = db.query_one(
        "SELECT * FROM api_keys WHERE key_hash = ? AND enabled = 1",
        (sha256_hex(key),),
    )
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "invalid_api_key", "message": "API Key 无效或已吊销"},
        )
    # 最后使用时间做一分钟级节流，避免每次请求都写库
    last = row["last_used_at"] or 0
    if db.now() - last > 60:
        db.execute("UPDATE api_keys SET last_used_at = ? WHERE id = ?", (db.now(), row["id"]))
    return dict(row)


# ---------------------------------------------------------------- 登录限速


_login_attempts: dict[str, list[float]] = {}


def login_allowed(ip: str) -> bool:
    now = time.time()
    bucket = [t for t in _login_attempts.get(ip, []) if now - t < 300]
    _login_attempts[ip] = bucket
    return len(bucket) < 10


def record_login_failure(ip: str) -> None:
    _login_attempts.setdefault(ip, []).append(time.time())
