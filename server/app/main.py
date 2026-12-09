"""Host Monitor 服务端入口。

启动：python -m app.main
或：  uvicorn app.main:app --host 0.0.0.0 --port 8848
"""
from __future__ import annotations

import asyncio
import logging
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from . import config, db, realtime, security, store
from .routers import admin, agent, agent_api, public

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-7s %(name)s | %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("hwm")

START_TS = int(time.time())
_last_cleanup = 0.0
_last_offline_check = 0.0


async def _ticker() -> None:
    """每 3 秒广播一次快照；每 10 秒判定离线；每小时清理过期数据。"""
    global _last_cleanup, _last_offline_check
    while True:
        try:
            await asyncio.sleep(config.PUSH_INTERVAL_SEC)
            payload = await run_in_threadpool(store.build_overview)
            realtime.hub.broadcast({"type": "snapshot", **payload})

            now_mono = time.monotonic()
            if now_mono - _last_offline_check > 10:
                _last_offline_check = now_mono
                await run_in_threadpool(store.check_offline)
            if now_mono - _last_cleanup > 3600:
                _last_cleanup = now_mono
                await run_in_threadpool(store.cleanup)
        except asyncio.CancelledError:
            raise
        except Exception:                       # 后台任务不允许因单次异常退出
            logger.exception("后台广播任务异常")


@asynccontextmanager
async def lifespan(app: FastAPI):
    config.ensure_dirs()
    db.init_db()
    security.init_credentials()
    store.prime_state()
    store.add_audit("system", "startup", "", f"服务启动，端口 {config.PORT}")
    logger.info("数据库：%s", config.DB_PATH)
    if config.PASSWORD_FILE.exists():
        logger.info("初始管理员密码文件：%s", config.PASSWORD_FILE)
    logger.info("监控端：http://<本机IP>:%s/   管理端：http://<本机IP>:%s/admin", config.PORT, config.PORT)
    task = asyncio.create_task(_ticker())
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title="Host Monitor",
    version=config.VERSION,
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url=None,
    openapi_url="/api/openapi.json",
)

app.include_router(agent.router)
app.include_router(public.router)
app.include_router(agent_api.router)
app.include_router(admin.public_router)
app.include_router(admin.router)


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    detail = exc.detail
    if isinstance(detail, dict) and "code" in detail:
        body = {"error": detail}
    elif isinstance(detail, dict) and "error" in detail:
        body = detail
    else:
        body = {"error": {"code": "http_error", "message": str(detail)}}
    return JSONResponse(status_code=exc.status_code, content=body)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    first = exc.errors()[0] if exc.errors() else {}
    message = first.get("msg", "请求参数不正确")
    return JSONResponse(
        status_code=400,
        content={"error": {"code": "validation_error", "message": f"参数错误：{message}"}},
    )


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response: Response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.get("/healthz", include_in_schema=False)
def healthz():
    return {"ok": True, "version": config.VERSION, "build": config.BUILD, "time": db.now(), "uptime": db.now() - START_TS}


@app.get("/ws/live", include_in_schema=False)
async def ws_placeholder():
    raise HTTPException(status_code=426, detail={"code": "upgrade_required", "message": "请使用 WebSocket 连接"})


@app.websocket("/ws/live")
async def websocket_live(websocket: WebSocket):
    await websocket.accept()
    queue = realtime.hub.register()
    try:
        payload = await run_in_threadpool(store.build_overview)
        await websocket.send_json({"type": "snapshot", **payload})
        while True:
            data = await queue.get()
            await websocket.send_json(data)
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        realtime.hub.unregister(queue)


# ---------------------------------------------------------------- 静态资源


def _dist_file(name: str) -> Path | None:
    path = config.WEB_DIST / name
    return path if path.exists() else None


if (config.WEB_DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(config.WEB_DIST / "assets")), name="assets")


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    icon = _dist_file("favicon.ico")
    if icon:
        return FileResponse(icon)
    return Response(status_code=204)


@app.get("/{full_path:path}", include_in_schema=False)
async def spa_fallback(full_path: str):
    if full_path.startswith(("api/", "ws/")):
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "接口不存在"})

    if full_path == "api-docs" or full_path.startswith("api-docs/"):
        page = _dist_file("apidocs.html")
    elif full_path.startswith("admin"):
        page = _dist_file("admin.html")
    else:
        page = _dist_file("index.html")

    if page is None:
        return JSONResponse(
            status_code=503,
            content={
                "error": {
                    "code": "web_not_built",
                    "message": "前端尚未构建，请在 web/ 目录执行 pnpm install && pnpm build，或使用 pnpm dev 开发模式。",
                }
            },
        )

    if full_path and not full_path.startswith("admin") and full_path != "":
        direct = _dist_file(full_path)
        if direct and direct.is_file():
            return FileResponse(direct)

    return FileResponse(page, headers={"Cache-Control": "no-cache"})


def main() -> None:
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=config.HOST,
        port=config.PORT,
        log_level="info",
        access_log=False,
        reload=False,
    )


if __name__ == "__main__":
    main()
