"""HTTP 客户端：健康检查、主机注册、周期上报。

- 注册：``POST /api/agent/register``
- 上报：``POST /api/agent/report``，头 ``X-Agent-Token``，超时 (5, 10)
- 断网：指数退避 5 → 60 秒，成功后恢复服务端下发的间隔（默认 5 秒）
- 401/403：判定登记失效，回调上层提示并打开登记窗口（只处理一次）
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable

import requests

from . import __version__

_log = logging.getLogger(__name__)

DEFAULT_TIMEOUT: tuple[float, float] = (5.0, 10.0)
MAX_BACKOFF = 60.0

_ERROR_MESSAGES = {
    400: "请求参数有误",
    401: "登记令牌无效或已失效",
    403: "主机未获授权或被禁用",
    404: "接口不存在，请检查服务端地址",
    409: "该主机已登记过",
    429: "请求过于频繁，请稍后再试",
    500: "服务端内部错误",
}


class ApiError(Exception):
    """服务端返回的非 2xx 响应。"""

    def __init__(self, status: int, code: str = "", message: str = "", payload: dict[str, Any] | None = None) -> None:
        self.status = status
        self.code = code or ""
        self.message = message or _ERROR_MESSAGES.get(status, f"HTTP {status}")
        self.payload = payload or {}
        super().__init__(self.message)


def normalize_server_url(url: str) -> str:
    text = (url or "").strip()
    if not text:
        return ""
    if "://" not in text:
        text = "http://" + text
    return text.rstrip("/")


def _parse_error(response: requests.Response) -> ApiError:
    code = ""
    message = ""
    payload: dict[str, Any] = {}
    try:
        data = response.json()
    except ValueError:
        data = None
    if isinstance(data, dict):
        payload = data
        error = data.get("error")
        if isinstance(error, dict):
            code = str(error.get("code") or "")
            message = str(error.get("message") or "")
        elif isinstance(error, str):
            message = error
        if not message:
            message = str(data.get("message") or data.get("detail") or "")
    if not message:
        message = _ERROR_MESSAGES.get(response.status_code, f"HTTP {response.status_code}")
    return ApiError(response.status_code, code, message, payload)


def _new_session() -> requests.Session:
    session = requests.Session()
    session.trust_env = False  # 局域网直连，避免系统代理干扰
    session.headers.update(
        {
            "User-Agent": f"hwm-agent/{__version__}",
            "Accept": "application/json",
        }
    )
    return session


def check_health(server_url: str, timeout: float = 5.0) -> dict[str, Any]:
    """GET /healthz；成功返回响应 dict，失败抛 requests 异常或 ApiError。"""
    base = normalize_server_url(server_url)
    if not base:
        raise ValueError("服务端地址为空")
    with _new_session() as session:
        response = session.get(f"{base}/healthz", timeout=(timeout, timeout))
    if response.status_code >= 400:
        raise _parse_error(response)
    try:
        return response.json()
    except ValueError as exc:
        raise ApiError(response.status_code, "invalid_response", "服务端返回内容不是 JSON") from exc


def register_host(
    server_url: str,
    body: dict[str, Any],
    timeout: tuple[float, float] = (5.0, 15.0),
) -> dict[str, Any]:
    """POST /api/agent/register，返回 agent_id / agent_token 等。"""
    base = normalize_server_url(server_url)
    if not base:
        raise ValueError("服务端地址为空")
    with _new_session() as session:
        response = session.post(f"{base}/api/agent/register", json=body, timeout=timeout)
    if response.status_code >= 400:
        raise _parse_error(response)
    data = response.json()
    if not isinstance(data, dict) or not data.get("agent_id") or not data.get("agent_token"):
        raise ApiError(response.status_code, "invalid_response", "服务端响应缺少 agent_id / agent_token")
    return data


@dataclass
class LinkStatus:
    """托盘状态栏展示用的链路状态。"""

    connected: bool = False
    pending: bool = False
    cpu: float | None = None
    gpu: float | None = None
    message: str = "尚未上报"
    failures: int = 0
    last_ok_ts: float | None = None


class ReportClient:
    """单台主机的上报客户端（Session 复用，令牌可热更新）。"""

    def __init__(
        self,
        server_url: str,
        agent_token: str,
        timeout: tuple[float, float] = DEFAULT_TIMEOUT,
        logger: logging.Logger | None = None,
    ) -> None:
        self.server_url = normalize_server_url(server_url)
        self.agent_token = agent_token
        self.timeout = timeout
        self.log = logger or _log
        self._session = _new_session()

    def close(self) -> None:
        try:
            self._session.close()
        except Exception:  # noqa: BLE001
            pass

    def _request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        headers = kwargs.pop("headers", {})
        if self.agent_token:
            headers["X-Agent-Token"] = self.agent_token
        response = self._session.request(
            method,
            f"{self.server_url}{path}",
            headers=headers,
            timeout=self.timeout,
            **kwargs,
        )
        if response.status_code >= 400:
            raise _parse_error(response)
        if not response.content:
            return {}
        try:
            data = response.json()
        except ValueError:
            return {}
        return data if isinstance(data, dict) else {}

    def report(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/api/agent/report", json=payload)

    def fetch_config(self) -> dict[str, Any]:
        return self._request("GET", "/api/agent/config")

    def unregister(self) -> dict[str, Any]:
        return self._request("POST", "/api/agent/unregister")


class Reporter:
    """采集 + 上报循环，独立线程运行，可被 ``stop()`` 立即唤醒退出。"""

    def __init__(
        self,
        client: ReportClient,
        collector: Any,
        *,
        report_interval: int = 5,
        collect_processes: bool = True,
        agent_id: str = "",
        on_status: Callable[[LinkStatus], None] | None = None,
        on_token_invalid: Callable[[ApiError], None] | None = None,
        on_snapshot: Callable[[dict[str, Any]], None] | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        self.client = client
        self.collector = collector
        self.report_interval = max(2, int(report_interval or 5))
        self.collect_processes = collect_processes
        self.agent_id = agent_id
        self.on_status = on_status or (lambda status: None)
        self.on_token_invalid = on_token_invalid or (lambda error: None)
        self.on_snapshot = on_snapshot
        self.log = logger or _log
        self.status = LinkStatus()
        self.last_snapshot: dict[str, Any] | None = None
        self._stop = threading.Event()

    # ------------------------------------------------------------------ #
    def stop(self) -> None:
        self._stop.set()

    def stopped(self) -> bool:
        return self._stop.is_set()

    def _publish(self, **changes: Any) -> None:
        for key, value in changes.items():
            setattr(self.status, key, value)
        try:
            self.on_status(self.status)
        except Exception:  # noqa: BLE001 - 回调异常不能影响上报循环
            self.log.debug("状态回调异常", exc_info=True)

    def _metrics_summary(self, snapshot: dict[str, Any]) -> tuple[float | None, float | None]:
        metrics = snapshot.get("metrics") or {}
        cpu = (metrics.get("cpu") or {}).get("percent")
        gpu_values = [
            gpu.get("util")
            for gpu in (metrics.get("gpus") or [])
            if isinstance(gpu, dict) and gpu.get("util") is not None
        ]
        gpu = max(gpu_values) if gpu_values else None
        return cpu, gpu

    # ------------------------------------------------------------------ #
    def run(self) -> None:
        interval = float(self.report_interval)
        base_interval = float(self.report_interval)
        failures = 0

        # 采集器初始化后立即上报会得到一个亚秒级窗口，CPU/网络速率为 0；
        # 首次上报前等 1 秒，保证第一条快照就是有意义的采样。
        if self._stop.wait(1.0):
            return

        while not self._stop.is_set():
            started = time.monotonic()
            try:
                snapshot = self.collector.collect(with_processes=self.collect_processes)
            except Exception as exc:  # noqa: BLE001 - 采集降级已内部处理，这里兜底
                self.log.warning("采集异常：%s", exc)
                self._stop.wait(base_interval)
                continue

            self.last_snapshot = snapshot
            cpu, gpu = self._metrics_summary(snapshot)
            payload = {
                "agent_id": self.agent_id,
                "agent_version": __version__,
                "timestamp": int(time.time()),
                **snapshot,
            }

            if self.on_snapshot is not None:
                try:
                    self.on_snapshot(payload)
                except Exception:  # noqa: BLE001 - 输出失败不影响上报
                    self.log.debug("快照输出回调异常", exc_info=True)

            delay = interval
            try:
                response = self.client.report(payload)
            except ApiError as exc:
                if exc.status in (401, 403):
                    self.log.warning("上报被拒绝（HTTP %s %s）：令牌失效", exc.status, exc.code)
                    self._publish(
                        connected=False,
                        pending=False,
                        cpu=cpu,
                        gpu=gpu,
                        message="登记已失效",
                        failures=failures + 1,
                    )
                    try:
                        self.on_token_invalid(exc)
                    except Exception:  # noqa: BLE001
                        self.log.debug("失效回调异常", exc_info=True)
                    return  # 交给上层重新登记后再启动新循环
                failures += 1
                delay = min(MAX_BACKOFF, base_interval * (2 ** (failures - 1)))
                self.log.warning(
                    "上报失败（HTTP %s %s）：%s，%.0f 秒后重试",
                    exc.status,
                    exc.code,
                    exc.message,
                    delay,
                )
                self._publish(
                    connected=False,
                    cpu=cpu,
                    gpu=gpu,
                    message=f"重连中（{exc.message}）",
                    failures=failures,
                )
            except requests.RequestException as exc:
                failures += 1
                delay = min(MAX_BACKOFF, base_interval * (2 ** (failures - 1)))
                self.log.warning("网络异常：%s，%.0f 秒后重试", exc, delay)
                self._publish(
                    connected=False,
                    cpu=cpu,
                    gpu=gpu,
                    message="重连中（网络不可达）",
                    failures=failures,
                )
            except Exception as exc:  # noqa: BLE001
                failures += 1
                delay = min(MAX_BACKOFF, base_interval * (2 ** (failures - 1)))
                self.log.warning("上报异常：%s", exc)
                self._publish(connected=False, cpu=cpu, gpu=gpu, message=f"重连中（{exc}）", failures=failures)
            else:
                failures = 0
                pending = str(response.get("status") or "").lower() == "pending"
                server_interval = self._adopt_interval(response.get("report_interval"))
                if server_interval is not None:
                    interval = server_interval
                    base_interval = server_interval
                else:
                    interval = base_interval = float(self.report_interval)
                self._publish(
                    connected=True,
                    pending=pending,
                    cpu=cpu,
                    gpu=gpu,
                    failures=0,
                    message="等待管理员审批" if pending else "",
                    last_ok_ts=time.time(),
                )

            # 采集本身耗时不应挤压上报周期
            elapsed = time.monotonic() - started
            self._stop.wait(max(0.5, delay - elapsed))

    @staticmethod
    def _adopt_interval(value: Any) -> float | None:
        try:
            number = float(value)
        except (TypeError, ValueError):
            return None
        if number <= 0:
            return None
        return max(2.0, min(300.0, number))
