"""领域逻辑：主机台账、快照、时序、事件、审计、空闲 GPU 评分。"""
from __future__ import annotations

import json
import math
import re
import time
import uuid
from typing import Any, Iterable, Optional

from . import config, db, security

# 内存中的最新快照与状态机（进程级，重启后从 snapshots 表恢复）
_latest: dict[str, dict] = {}
_state: dict[str, str] = {}
_busy: dict[str, bool] = {}
_last_busy: dict[str, int] = {}
_gpu_last_active: dict[str, dict[int, int]] = {}
_last_sample: dict[str, int] = {}
_busy_event_at: dict[str, int] = {}
_BUSY_EVENT_COOLDOWN = 180
_offline_event_at: dict[str, int] = {}


class RegisterError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


# ------------------------------------------------------------------ 通用


def _loads(raw: str | None, default: Any) -> Any:
    if not raw:
        return default
    try:
        return json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return default


def _f(value: Any, default: Optional[float] = None) -> Optional[float]:
    try:
        if value is None:
            return default
        number = float(value)
        if math.isnan(number) or math.isinf(number):
            return default
        return number
    except (TypeError, ValueError):
        return default


def _i(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def row_to_host(row) -> dict:
    return {
        "id": row["id"],
        "hostname": row["hostname"],
        "display_name": row["display_name"],
        "group": row["group_name"] or "",
        "owner": row["owner"] or "",
        "note": row["note"] or "",
        "os": row["os"] or "",
        "os_version": row["os_version"] or "",
        "arch": row["arch"] or "",
        "cpu_model": row["cpu_model"] or "",
        "cpu_cores": row["cpu_cores"] or 0,
        "cpu_threads": row["cpu_threads"] or 0,
        "mem_total": row["mem_total"] or 0,
        "boot_time": row["boot_time"] or 0,
        "gpus": _loads(row["gpus_json"], []),
        "disks": _loads(row["disks_json"], []),
        "ip": row["ip"] or "",
        "macs": _loads(row["macs_json"], []),
        "agent_version": row["agent_version"] or "",
        "status": row["status"],
        "tags": _loads(row["tags_json"], []),
        "created_at": row["created_at"],
        "approved_at": row["approved_at"],
        "last_seen": row["last_seen"],
        "last_busy_at": row["last_busy_at"],
        "gpu_last_active": _loads(row["gpu_last_active_json"], {}),
        "autorun": _loads(row["autorun_json"], {}),
        "autorun_at": row["autorun_at"],
        "token_prefix": row["token_prefix"] or "",
    }


# ------------------------------------------------------------------ 设置


def get_settings() -> dict:
    settings = dict(config.DEFAULT_SETTINGS)
    for row in db.query("SELECT key, value FROM settings"):
        if row["key"] in settings:
            parsed = _loads(row["value"], settings[row["key"]])
            settings[row["key"]] = parsed
    return settings


_SETTING_BOUNDS = {
    "report_interval_sec": (1, 120),
    "offline_after_sec": (10, 3600),
    "sample_interval_sec": (5, 600),
    "retention_days": (1, 365),
    "cpu_busy_threshold": (1, 100),
    "gpu_busy_threshold": (1, 100),
    "mem_busy_threshold": (1, 100),
    "idle_window_min": (1, 1440),
    "spark_points": (10, 240),
    "default_range": ("1h", "6h", "24h", "7d"),
}


def update_settings(patch: dict) -> dict:
    current = get_settings()
    for key, value in patch.items():
        if key not in config.DEFAULT_SETTINGS:
            continue
        if key in _SETTING_BOUNDS:
            low, high = _SETTING_BOUNDS[key]
            if isinstance(low, str):
                if value not in (low, high):
                    continue
            else:
                try:
                    value = max(low, min(high, int(value)))
                except (TypeError, ValueError):
                    continue
        if key == "site_name":
            value = str(value)[:80]
        if key in ("auto_approve", "require_enrollment_key", "agent_api_enabled"):
            value = bool(value)
        if key == "enrollment_key":
            value = str(value).strip()[:64]
        current[key] = value
        security.set_setting(key, value)
    _recompute_idle_window(current)
    return current


# ------------------------------------------------------------------ 事件与审计


def add_event(host_id: str | None, level: str, kind: str, message: str) -> None:
    db.execute(
        "INSERT INTO events (ts, host_id, level, kind, message) VALUES (?,?,?,?,?)",
        (db.now(), host_id, level, kind, message[:240]),
    )


def list_events(limit: int = 30, host_id: str | None = None) -> list[dict]:
    limit = max(1, min(200, int(limit)))
    if host_id:
        rows = db.query(
            "SELECT e.*, h.display_name AS host_name FROM events e "
            "LEFT JOIN hosts h ON h.id = e.host_id WHERE e.host_id = ? "
            "ORDER BY e.id DESC LIMIT ?",
            (host_id, limit),
        )
    else:
        rows = db.query(
            "SELECT e.*, h.display_name AS host_name FROM events e "
            "LEFT JOIN hosts h ON h.id = e.host_id ORDER BY e.id DESC LIMIT ?",
            (limit,),
        )
    return [
        {
            "id": r["id"],
            "ts": r["ts"],
            "host_id": r["host_id"],
            "host_name": r["host_name"] or "系统",
            "level": r["level"],
            "kind": r["kind"],
            "message": r["message"],
        }
        for r in rows
    ]


def add_audit(actor: str, action: str, target: str = "", detail: str = "") -> None:
    db.execute(
        "INSERT INTO audit (ts, actor, action, target, detail) VALUES (?,?,?,?,?)",
        (db.now(), actor, action, target[:120], detail[:500]),
    )


def list_audit(limit: int = 50) -> list[dict]:
    rows = db.query("SELECT * FROM audit ORDER BY id DESC LIMIT ?", (max(1, min(500, limit)),))
    return [dict(r) for r in rows]


# ------------------------------------------------------------------ 注册


def _find_duplicate(hostname: str, macs: list[str]):
    """主机名是唯一身份。MAC 不作为判重依据：虚拟网卡/网卡更换/克隆镜像
    都可能复用 MAC，按 MAC 判重会误伤正常机器。"""
    candidates = db.query("SELECT * FROM hosts WHERE lower(hostname) = lower(?)", (hostname,))
    return candidates[0] if candidates else None


def register_host(body: dict, ip: str) -> dict:
    settings = get_settings()
    host = body.get("host") or {}
    hostname = str(host.get("hostname") or "").strip()[:64]
    if not hostname:
        raise RegisterError("invalid_host", "缺少主机名", 400)

    # 优先使用被控端自报的局域网地址；客户端为 127.0.0.1（同机部署/代理）时回退到自报地址
    reported_ip = str(host.get("ip") or "").strip()
    if not reported_ip or reported_ip.startswith("127."):
        reported_ip = ip or ""

    if settings.get("require_enrollment_key"):
        expected = str(settings.get("enrollment_key") or "")
        given = str(body.get("enrollment_key") or "")
        if not expected or not security.constant_eq(given, expected):
            raise RegisterError("bad_enrollment_key", "注册码不正确，请联系管理员获取", 403)

    existing = _find_duplicate(hostname, host.get("macs") or [])
    if existing is not None:
        # 已审批/已禁用主机受令牌保护；管理员重置令牌后状态回到 pending，
        # 允许主机用同一 hostname 重新登记并覆盖令牌（审批前不会入库）。
        if existing["token_hash"] and existing["status"] != "pending":
            raise RegisterError(
                "duplicate_host",
                f"该主机已登记为「{existing['display_name']}」。如为换机或重装，请管理员在管理端重置令牌后再登记。",
                409,
            )
        # 管理员已重置令牌：允许原台账重新绑定
        host_id = existing["id"]
        status = "pending" if not settings.get("auto_approve") else "approved"
        token = security.new_secret(32)
        db.execute(
            "UPDATE hosts SET hostname=?, display_name=?, group_name=?, owner=?, note=?, os=?, "
            "os_version=?, arch=?, cpu_model=?, cpu_cores=?, cpu_threads=?, mem_total=?, boot_time=?, "
            "gpus_json=?, disks_json=?, ip=?, macs_json=?, agent_version=?, status=?, tags_json=?, "
            "token_hash=?, token_prefix=?, last_seen=? WHERE id=?",
            (
                hostname, str(body.get("display_name") or hostname)[:64],
                str(body.get("group") or "")[:40], str(body.get("owner") or "")[:40],
                str(body.get("note") or "")[:200], str(host.get("os") or "")[:80],
                str(host.get("os_version") or "")[:40], str(host.get("arch") or "")[:20],
                str(host.get("cpu_model") or "")[:120], _i(host.get("cpu_cores")),
                _i(host.get("cpu_threads")), _i(host.get("mem_total")), _i(host.get("boot_time")),
                json.dumps(host.get("gpus") or [], ensure_ascii=False),
                json.dumps(host.get("disks") or [], ensure_ascii=False),
                reported_ip or existing["ip"] or "",
                json.dumps(host.get("macs") or [], ensure_ascii=False),
                str(body.get("agent_version") or "")[:20], status, existing["tags_json"] or "[]",
                security.sha256_hex(token), token[:10], db.now(), host_id,
            ),
        )
        add_event(host_id, "info", "registered",
                  f"主机「{body.get('display_name') or hostname}」重新登记，等待管理员审批"
                  if status == "pending" else f"主机「{body.get('display_name') or hostname}」重新登记")
        return {
            "agent_id": host_id, "agent_token": token, "status": status,
            "server_time": db.now(), "report_interval": settings["report_interval_sec"],
            "message": "已重新登记" if status == "approved" else "已登记，等待管理员审批",
        }

    host_id = uuid.uuid4().hex
    token = security.new_secret(32)
    status = "approved" if settings.get("auto_approve") else "pending"
    display_name = str(body.get("display_name") or hostname).strip()[:64] or hostname
    db.execute(
        "INSERT INTO hosts (id, hostname, display_name, group_name, owner, note, os, os_version, arch, "
        "cpu_model, cpu_cores, cpu_threads, mem_total, boot_time, gpus_json, disks_json, ip, macs_json, "
        "agent_version, status, tags_json, token_hash, token_prefix, created_at, approved_at, last_seen) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            host_id, hostname, display_name, str(body.get("group") or "")[:40],
            str(body.get("owner") or "")[:40], str(body.get("note") or "")[:200],
            str(host.get("os") or "")[:80], str(host.get("os_version") or "")[:40],
            str(host.get("arch") or "")[:20], str(host.get("cpu_model") or "")[:120],
            _i(host.get("cpu_cores")), _i(host.get("cpu_threads")), _i(host.get("mem_total")),
            _i(host.get("boot_time")), json.dumps(host.get("gpus") or [], ensure_ascii=False),
            json.dumps(host.get("disks") or [], ensure_ascii=False), reported_ip,
            json.dumps(host.get("macs") or [], ensure_ascii=False),
            str(body.get("agent_version") or "")[:20], status, "[]",
            security.sha256_hex(token), token[:10], db.now(),
            db.now() if status == "approved" else None, db.now(),
        ),
    )
    add_event(host_id, "info", "registered",
              f"新主机「{display_name}」登记" + ("，已自动审批" if status == "approved" else "，等待审批"))
    return {
        "agent_id": host_id, "agent_token": token, "status": status,
        "server_time": db.now(), "report_interval": settings["report_interval_sec"],
        "message": "主机已登记" if status == "approved" else "已登记，等待管理员审批",
    }


def reset_agent_token(host_id: str) -> str:
    token = security.new_secret(32)
    db.execute(
        "UPDATE hosts SET token_hash = ?, token_prefix = ?, status = 'pending', approved_at = NULL WHERE id = ?",
        (security.sha256_hex(token), token[:10], host_id),
    )
    _latest.pop(host_id, None)
    _state.pop(host_id, None)
    add_event(host_id, "warn", "registered", "管理员重置了接入令牌，等待主机重新登记")
    return token


# ------------------------------------------------------------------ 上报


def _gpu_aggregate(gpus: Iterable[dict]) -> dict:
    utils = [_f(g.get("util")) for g in gpus]
    utils = [u for u in utils if u is not None]
    mem_pcts = [_f(g.get("mem_percent")) for g in gpus]
    mem_pcts = [m for m in mem_pcts if m is not None]
    temps = [_f(g.get("temp")) for g in gpus]
    temps = [t for t in temps if t is not None]
    free = [
        max(0, _i(g.get("mem_total")) - _i(g.get("mem_used")))
        for g in gpus if _i(g.get("mem_total")) > 0
    ]
    return {
        "util": max(utils) if utils else None,
        "mem_percent": max(mem_pcts) if mem_pcts else None,
        "temp": max(temps) if temps else None,
        "free_mem": max(free) if free else 0,
    }


_PORT_SUFFIX = re.compile(r"\s*[（(]\s*(?:端口|port)?\s*[:：]?\s*\d{2,5}\s*[)）]\s*$", re.IGNORECASE)


def _program_label(name: str) -> str:
    """去掉备注名末尾人为附加的端口，例如 MSST API (7862)。"""
    raw = str(name or "").strip()
    cleaned = _PORT_SUFFIX.sub("", raw).strip()
    return cleaned or raw


def _autorun_top(programs: list[dict]) -> dict | None:
    if not programs:
        return None
    candidates = [p for p in programs if _i(p.get("gpu_mem_mib")) > 0]
    if not candidates:
        return None
    top = max(candidates, key=lambda p: (_i(p.get("gpu_mem_mib")), _i(p.get("pid"))))
    return {
        "name": top.get("name") or top.get("display_name") or "未命名程序",
        "display_name": top.get("display_name") or top.get("name") or "未命名程序",
        "gpu_mem_mib": _i(top.get("gpu_mem_mib")),
        "pid": _i(top.get("pid")) or None,
    }


def save_autorun(host: dict, body: dict) -> dict:
    """保存 autorun 当前运行程序快照（按 Agent 令牌归属主机）。"""
    programs: list[dict] = []
    for item in (body or {}).get("programs") or []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()[:120]
        if not name:
            continue
        if str(item.get("status") or "running").lower() != "running":
            continue
        programs.append({
            "program_id": str(item.get("program_id") or "")[:64],
            "name": name,
            "display_name": _program_label(name)[:80],
            "pid": _i(item.get("pid")) or None,
            "gpu_mem_mib": max(0, _i(item.get("gpu_mem_mib"))),
        })
        if len(programs) >= 64:
            break
    now = db.now()
    snapshot = {"updated_at": now, "programs": programs}
    db.execute(
        "UPDATE hosts SET autorun_json = ?, autorun_at = ? WHERE id = ?",
        (json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")), now, host["id"]),
    )
    return {"ok": True, "updated_at": now, "top": _autorun_top(programs)}


def compute_busy(metrics: dict, settings: dict) -> bool:
    cpu = _f((metrics.get("cpu") or {}).get("percent"), 0) or 0
    if cpu >= settings["cpu_busy_threshold"]:
        return True
    gpus = metrics.get("gpus") or []
    agg = _gpu_aggregate(gpus)
    if agg["util"] is not None and agg["util"] >= settings["gpu_busy_threshold"]:
        return True
    mem = _f((metrics.get("memory") or {}).get("percent"), 0) or 0
    return mem >= settings["mem_busy_threshold"]


def _disk_io(metrics: dict) -> tuple[float, float]:
    io = metrics.get("disk_io") or {}
    if io:
        return _f(io.get("read_bps"), 0) or 0, _f(io.get("write_bps"), 0) or 0
    read = write = 0.0
    for disk in metrics.get("disks") or []:
        read += _f(disk.get("read_bps"), 0) or 0
        write += _f(disk.get("write_bps"), 0) or 0
    return read, write


def _write_sample(host_id: str, ts: int, metrics: dict, interval: int) -> None:
    last = _last_sample.get(host_id)
    if last is None:
        last = int(db.scalar("SELECT MAX(ts) FROM samples WHERE host_id = ?", (host_id,), 0) or 0)
    if ts - last < interval:
        return
    bucket = (ts // interval) * interval
    if bucket <= last:
        return
    agg = _gpu_aggregate(metrics.get("gpus") or [])
    mem = metrics.get("memory") or {}
    net = metrics.get("network") or {}
    read, write = _disk_io(metrics)
    cpu = _f((metrics.get("cpu") or {}).get("percent"))
    db.execute(
        "INSERT OR REPLACE INTO samples (host_id, ts, cpu, mem_used, mem_total, mem_pct, gpu, gpu_mem, "
        "gpu_temp, net_rx, net_tx, disk_read, disk_write, temp, uptime) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            host_id, bucket, cpu, _i(mem.get("used")), _i(mem.get("total")), _f(mem.get("percent")),
            agg["util"], agg["mem_percent"], agg["temp"], _f(net.get("rx_bps"), 0),
            _f(net.get("tx_bps"), 0), read, write, _f((metrics.get("cpu") or {}).get("temp_c")),
            _i((metrics.get("system") or {}).get("uptime")),
        ),
    )
    for gpu in metrics.get("gpus") or []:
        util = _f(gpu.get("util"))
        if util is None:
            continue
        db.execute(
            "INSERT OR REPLACE INTO gpu_samples "
            "(host_id, ts, gpu_index, util, mem_used, mem_total, temp) VALUES (?,?,?,?,?,?,?)",
            (
                host_id, bucket, _i(gpu.get("index")), util,
                _i(gpu.get("mem_used")), _i(gpu.get("mem_total")), _f(gpu.get("temp")),
            ),
        )
    _last_sample[host_id] = bucket


def save_report(host: dict, body: dict, ip: str) -> dict:
    settings = get_settings()
    host_id = host["id"]
    server_ts = db.now()
    report_ts = _i(body.get("timestamp"), server_ts)
    if abs(report_ts - server_ts) > 300:       # 客户端时钟偏差过大时以服务端为准
        report_ts = server_ts

    new_ip = ip if ip and not ip.startswith("127.") else host["ip"]
    db.execute(
        "UPDATE hosts SET last_seen = ?, last_report_ts = ?, ip = COALESCE(NULLIF(?, ''), ip), "
        "agent_version = COALESCE(NULLIF(?, ''), agent_version) WHERE id = ?",
        (server_ts, report_ts, new_ip, str(body.get("agent_version") or "")[:20], host_id),
    )

    if host["status"] != "approved":
        return {
            "ok": True, "status": host["status"], "server_time": server_ts,
            "report_interval": settings["report_interval_sec"],
            "message": "主机尚未审批，数据未入库",
        }

    metrics = body.get("metrics") or {}
    processes = body.get("processes") or []
    processes = sorted(processes, key=lambda p: _f(p.get("cpu"), 0) or 0, reverse=True)[:40]
    gpu_processes = body.get("gpu_processes") or []
    snapshot = {
        "ts": report_ts,
        "received_at": server_ts,
        "metrics": metrics,
        "processes": processes,
        "gpu_processes": gpu_processes,
    }
    _latest[host_id] = snapshot
    db.execute(
        "INSERT INTO snapshots (host_id, ts, data_json) VALUES (?,?,?) "
        "ON CONFLICT(host_id) DO UPDATE SET ts = excluded.ts, data_json = excluded.data_json",
        (host_id, report_ts, json.dumps(snapshot, ensure_ascii=False)),
    )

    _write_sample(host_id, report_ts, metrics, int(settings["sample_interval_sec"]))

    if processes or gpu_processes:
        db.execute(
            "INSERT OR REPLACE INTO proc_snapshots (host_id, ts, data_json) VALUES (?,?,?)",
            (host_id, report_ts, json.dumps({"ts": report_ts, "processes": processes,
                                             "gpu_processes": gpu_processes}, ensure_ascii=False)),
        )
        db.execute(
            "DELETE FROM proc_snapshots WHERE host_id = ? AND ts <= "
            "(SELECT ts FROM proc_snapshots WHERE host_id = ? ORDER BY ts DESC LIMIT 1 OFFSET 120)",
            (host_id, host_id),
        )

    name = host["display_name"]
    if _state.get(host_id) != "online":
        _state[host_id] = "online"
        add_event(host_id, "info", "online", f"主机「{name}」上线")

    busy = compute_busy(metrics, settings)
    previous_busy = _busy.get(host_id)
    cooldown_ok = server_ts - _busy_event_at.get(host_id, 0) > _BUSY_EVENT_COOLDOWN
    if busy and previous_busy is False and cooldown_ok:
        add_event(host_id, "warn", "busy", f"主机「{name}」进入高负载")
        _busy_event_at[host_id] = server_ts
    elif busy is False and previous_busy is True and cooldown_ok:
        add_event(host_id, "info", "busy", f"主机「{name}」负载回落")
        _busy_event_at[host_id] = server_ts
    _busy[host_id] = busy
    if busy:
        _last_busy[host_id] = server_ts
        db.execute("UPDATE hosts SET last_busy_at = ? WHERE id = ?", (server_ts, host_id))
    gpu_activity = _gpu_last_active.setdefault(host_id, {})
    gpu_changed = False
    for gpu in metrics.get("gpus") or []:
        util = _f(gpu.get("util"))
        if util is not None and util > 10:
            index = _i(gpu.get("index"))
            gpu_activity[index] = server_ts
            gpu_changed = True
    if gpu_changed:
        db.execute(
            "UPDATE hosts SET gpu_last_active_json = ? WHERE id = ?",
            (json.dumps(gpu_activity, separators=(",", ":")), host_id),
        )

    return {
        "ok": True, "status": "approved", "server_time": server_ts,
        "report_interval": settings["report_interval_sec"], "message": "",
    }


def prime_state() -> None:
    """服务启动时恢复最新快照与在线状态，避免大量重复上线事件。"""
    settings = get_settings()
    now = db.now()
    for row in db.query("SELECT * FROM hosts"):
        data = db.query_one("SELECT * FROM snapshots WHERE host_id = ?", (row["id"],))
        if data:
            _latest[row["id"]] = _loads(data["data_json"], {})
        online = (
            row["status"] == "approved"
            and row["last_seen"]
            and now - row["last_seen"] <= settings["offline_after_sec"]
        )
        _state[row["id"]] = "online" if online else "offline"
        snapshot = _latest.get(row["id"])
        _busy[row["id"]] = compute_busy((snapshot or {}).get("metrics") or {}, settings)
        raw_gpu = _loads(row["gpu_last_active_json"], {})
        if raw_gpu:
            _gpu_last_active[row["id"]] = {int(key): int(value) for key, value in raw_gpu.items()}
        else:
            # 旧数据没有逐卡状态：只要窗口内有 GPU 样本 >10%，保守地标记所有卡活跃
            gpu_rows = _loads(row["gpus_json"], [])
            sample = db.query_one(
                "SELECT MAX(ts) AS ts FROM samples WHERE host_id = ? AND ts >= ? AND gpu >= 11",
                (row["id"], now - max(1, int(settings.get("idle_window_min", 30))) * 60),
            )
            if gpu_rows and sample and sample["ts"] is not None:
                _gpu_last_active[row["id"]] = {
                    _i(gpu.get("index")): int(sample["ts"]) for gpu in gpu_rows
                }
    _recompute_idle_window(settings, now)


def _recompute_idle_window(settings: dict | None = None, now: int | None = None) -> None:
    """从样本回填最近一次高负载时间；只保留窗口内的记录。"""
    settings = settings or get_settings()
    now = now if now is not None else db.now()
    window = max(1, int(settings.get("idle_window_min", 30))) * 60
    rows = db.query(
        "SELECT host_id, MAX(ts) AS last_busy FROM samples "
        "WHERE ts >= ? AND (cpu >= ? OR gpu >= ? OR mem_pct >= ?) "
        "GROUP BY host_id",
        (
            now - window,
            settings["cpu_busy_threshold"],
            settings["gpu_busy_threshold"],
            settings["mem_busy_threshold"],
        ),
    )
    recent = {row["host_id"]: int(row["last_busy"]) for row in rows if row["last_busy"] is not None}
    persisted = {
        row["id"]: int(row["last_busy_at"])
        for row in db.query("SELECT id, last_busy_at FROM hosts WHERE last_busy_at IS NOT NULL")
    }
    _last_busy.clear()
    for host_id, busy in _busy.items():
        if busy:
            _last_busy[host_id] = now
        else:
            stamps = [recent.get(host_id), persisted.get(host_id)]
            latest = max((stamp for stamp in stamps if stamp), default=None)
            if latest is not None:
                _last_busy[host_id] = latest


def check_offline(settings: dict | None = None) -> None:
    settings = settings or get_settings()
    now = db.now()
    for row in db.query("SELECT id, display_name, last_seen, status FROM hosts WHERE status = 'approved'"):
        last_seen = row["last_seen"] or 0
        if last_seen and now - last_seen > settings["offline_after_sec"]:
            if _state.get(row["id"]) == "online" and now - _offline_event_at.get(row["id"], 0) > 120:
                _state[row["id"]] = "offline"
                _offline_event_at[row["id"]] = now
                add_event(row["id"], "crit", "offline", f"主机「{row['display_name']}」离线")
        elif last_seen and _state.get(row["id"]) is None:
            _state[row["id"]] = "online"


# ------------------------------------------------------------------ 汇总视图


def _sparklines(settings: dict) -> dict[str, dict[str, list[float]]]:
    since = db.now() - 3600
    rows = db.query(
        "SELECT host_id, ts, cpu, gpu, mem_pct FROM samples WHERE ts >= ? ORDER BY ts ASC", (since,)
    )
    buckets: dict[str, dict[str, list[float]]] = {}
    for row in rows:
        item = buckets.setdefault(row["host_id"], {"cpu": [], "gpu": [], "mem": []})
        for key, column in (("cpu", "cpu"), ("gpu", "gpu"), ("mem", "mem_pct")):
            value = _f(row[column])
            if value is not None:
                item[key].append(round(value, 1))
    limit = int(settings.get("spark_points", 60))
    return {hid: {k: v[-limit:] for k, v in series.items()} for hid, series in buckets.items()}


def summarize(row, snapshot: dict | None, settings: dict, now: int | None = None,
              spark: dict | None = None, peak_host: dict | None = None,
              peak_gpus: dict[int, dict] | None = None) -> dict:
    now = now or db.now()
    host = row_to_host(row) if not isinstance(row, dict) else row
    metrics = (snapshot or {}).get("metrics") or {}
    cpu = metrics.get("cpu") or {}
    mem = metrics.get("memory") or {}
    gpus = metrics.get("gpus") or []
    disks = metrics.get("disks") or []
    net = metrics.get("network") or {}
    system = metrics.get("system") or {}
    agg = _gpu_aggregate(gpus)

    last_seen = host["last_seen"] or 0
    online = bool(
        host["status"] == "approved" and last_seen and now - last_seen <= settings["offline_after_sec"]
    )
    busy = online and compute_busy(metrics, settings)
    cpu_pct = _f(cpu.get("percent"))
    mem_pct = _f(mem.get("percent"))
    gpu_util = agg["util"] if gpus else None
    window_sec = max(1, int(settings.get("idle_window_min", 30))) * 60
    last_busy = _last_busy.get(host["id"])
    idle_for = (now - last_busy) if last_busy else None
    stable = last_busy is None or (idle_for is not None and idle_for >= window_sec)
    idle = bool(
        online and not busy and stable
        and (cpu_pct or 0) <= 25
        and (gpu_util is None or gpu_util <= 10)
        and (mem_pct or 0) <= 70
    )
    autorun_raw = host.get("autorun") or {}
    autorun_updated = _i(autorun_raw.get("updated_at")) if isinstance(autorun_raw, dict) else 0
    autorun_stale = not autorun_updated or now - autorun_updated > 90
    autorun_programs = (autorun_raw.get("programs") or []) if isinstance(autorun_raw, dict) else []
    autorun_top = _autorun_top(autorun_programs) if not autorun_stale else None
    gpu_activity = _gpu_last_active.get(host["id"], {})
    peak_host = peak_host or {}
    peak_gpus = peak_gpus or {}
    peak_cpu = _f(peak_host.get("cpu"))
    peak_gpu = _f(peak_host.get("gpu"))
    peak_mem = _f(peak_host.get("mem"))
    peak_busy = bool(
        online and (
            (last_busy is not None and now - last_busy < window_sec)
            or (peak_cpu if peak_cpu is not None else cpu_pct or 0) >= settings["cpu_busy_threshold"]
            or (peak_gpu if peak_gpu is not None else gpu_util or 0) >= settings["gpu_busy_threshold"]
            or (peak_mem if peak_mem is not None else mem_pct or 0) >= settings["mem_busy_threshold"]
        )
    )
    gpu_payload = []
    for gpu in gpus:
        util = _f(gpu.get("util"))
        index = _i(gpu.get("index"))
        last_active = gpu_activity.get(index)
        gpu_is_idle = bool(
            online and util is not None and util <= 10
            and (last_active is None or now - last_active >= window_sec)
        )
        gpu_peak = peak_gpus.get(index) or {}
        peak_used = _i(gpu_peak.get("mem_used")) if gpu_peak else None
        peak_total = _i(gpu_peak.get("mem_total")) if gpu_peak else None
        gpu_payload.append({
            "index": gpu.get("index"),
            "name": gpu.get("name"),
            "vendor": gpu.get("vendor"),
            "util": util,
            "mem_used": _i(gpu.get("mem_used")),
            "mem_total": _i(gpu.get("mem_total")),
            "mem_percent": _f(gpu.get("mem_percent")),
            "temp": _f(gpu.get("temp")),
            "power_w": _f(gpu.get("power_w")),
            "fan_percent": _f(gpu.get("fan_percent")),
            "idle": gpu_is_idle,
            "last_active_at": last_active,
            "idle_for_sec": (now - last_active) if last_active else None,
            "peak_util": _f(gpu_peak.get("util")) if gpu_peak else None,
            "peak_mem_used": peak_used,
            "peak_mem_percent": (
                round(peak_used / peak_total * 100, 1) if peak_used is not None and peak_total else None
            ),
            "peak_temp": _f(gpu_peak.get("temp")) if gpu_peak else None,
        })
    process_list = sorted(
        (snapshot or {}).get("processes") or [],
        key=lambda p: _f(p.get("cpu"), 0) or 0,
        reverse=True,
    )
    top = process_list[0] if process_list else None
    disk_percent = max([_f(d.get("percent"), 0) or 0 for d in disks] or [0])

    return {
        "id": host["id"],
        "display_name": host["display_name"],
        "hostname": host["hostname"],
        "group": host["group"],
        "owner": host["owner"],
        "tags": host["tags"],
        "status": host["status"],
        "state": "online" if online else "offline",
        "busy": bool(busy),
        "idle": idle,
        "last_busy_at": last_busy,
        "idle_for_sec": idle_for,
        "peak_cpu": peak_cpu,
        "peak_gpu": peak_gpu,
        "peak_mem": peak_mem,
        "peak_busy": peak_busy,
        "peak_mem_used": _i(peak_host.get("mem_used")) if peak_host else None,
        "peak_window_min": max(1, int(settings.get("idle_window_min", 30))),
        "autorun": {
            "updated_at": autorun_updated,
            "stale": autorun_stale,
            "top": autorun_top,
            "programs": [] if autorun_stale else autorun_programs,
        },
        "ip": host["ip"],
        "os": host["os"],
        "agent_version": host["agent_version"],
        "last_seen": last_seen,
        "uptime": _i(system.get("uptime")),
        "cpu": {
            "model": host["cpu_model"],
            "cores": host["cpu_cores"],
            "threads": host["cpu_threads"],
            "percent": cpu_pct,
            "temp": _f(cpu.get("temp_c")),
            "freq_mhz": _f(cpu.get("freq_mhz")),
        },
        "memory": {
            "total": _i(mem.get("total")) or host["mem_total"],
            "used": _i(mem.get("used")),
            "percent": mem_pct,
            "swap_total": _i(mem.get("swap_total")),
            "swap_used": _i(mem.get("swap_used")),
        },
        "gpus": gpu_payload,
        "gpu_util": gpu_util,
        "gpu_mem_percent": agg["mem_percent"] if gpus else None,
        "gpu_free_mem": agg["free_mem"] if gpus else 0,
        "disks": [
            {
                "device": d.get("device"),
                "mountpoint": d.get("mountpoint"),
                "percent": _f(d.get("percent")),
                "total": _i(d.get("total")),
                "used": _i(d.get("used")),
                "fstype": d.get("fstype"),
                "read_bps": _f(d.get("read_bps")),
                "write_bps": _f(d.get("write_bps")),
            }
            for d in disks
        ],
        "disk_percent": disk_percent,
        "net": {"rx_bps": _f(net.get("rx_bps"), 0), "tx_bps": _f(net.get("tx_bps"), 0)},
        "process_count": _i(system.get("process_count")),
        "top_process": {"name": top.get("name"), "cpu": _f(top.get("cpu"))} if top else None,
        "spark": spark or {"cpu": [], "gpu": [], "mem": []},
    }


def _snapshot_for(host_id: str) -> dict | None:
    snapshot = _latest.get(host_id)
    if snapshot is not None:
        return snapshot
    row = db.query_one("SELECT data_json FROM snapshots WHERE host_id = ?", (host_id,))
    if row:
        snapshot = _loads(row["data_json"], {})
        _latest[host_id] = snapshot
        return snapshot
    return None


def _window_peaks(settings: dict, now: int) -> tuple[dict, dict]:
    """最近空闲窗口内的主机/GPU 峰值占用，用于前端的「窗口峰值」模式。"""
    window = max(1, int(settings.get("idle_window_min", 30))) * 60
    start = now - window
    host_rows = db.query(
        "SELECT host_id, MAX(cpu) AS cpu, MAX(mem_pct) AS mem, MAX(mem_used) AS mem_used, MAX(gpu) AS gpu "
        "FROM samples WHERE ts >= ? GROUP BY host_id",
        (start,),
    )
    gpu_rows = db.query(
        "SELECT host_id, gpu_index, MAX(util) AS util, MAX(mem_used) AS mem_used, "
        "MAX(mem_total) AS mem_total, MAX(temp) AS temp "
        "FROM gpu_samples WHERE ts >= ? GROUP BY host_id, gpu_index",
        (start,),
    )
    hosts = {
        row["host_id"]: {"cpu": row["cpu"], "mem": row["mem"], "mem_used": row["mem_used"], "gpu": row["gpu"]}
        for row in host_rows
    }
    gpus: dict[str, dict[int, dict]] = {}
    for row in gpu_rows:
        gpus.setdefault(row["host_id"], {})[int(row["gpu_index"])] = {
            "util": row["util"],
            "mem_used": row["mem_used"],
            "mem_total": row["mem_total"],
            "temp": row["temp"],
        }
    return hosts, gpus


def build_overview(include_pending: bool = False) -> dict:
    settings = get_settings()
    now = db.now()
    rows = db.query("SELECT * FROM hosts ORDER BY lower(display_name)")
    sparks = _sparklines(settings)
    peak_hosts, peak_gpus = _window_peaks(settings, now)
    hosts = []
    pending = 0
    for row in rows:
        if row["status"] == "pending":
            pending += 1
            if not include_pending:
                continue
        elif row["status"] != "approved":
            continue
        hosts.append(summarize(
            row, _snapshot_for(row["id"]), settings, now, sparks.get(row["id"]),
            peak_hosts.get(row["id"]), peak_gpus.get(row["id"]),
        ))

    online = [h for h in hosts if h["state"] == "online"]
    busy = [h for h in online if h["peak_busy"]]
    idle = [h for h in online if h["idle"]]
    # 只统计有利用率数据的 GPU（独显）；集显/未知驱动不参与算力口径
    gpus = [g for h in online for g in h["gpus"] if g.get("util") is not None]
    gpu_idle = [g for g in gpus if g.get("idle")]
    cpu_values = [h["cpu"]["percent"] for h in online if h["cpu"]["percent"] is not None]
    gpu_values = [g["util"] for g in gpus if g.get("util") is not None]
    mem_used = sum(h["memory"]["used"] for h in hosts)
    mem_total = sum(h["memory"]["total"] for h in hosts)
    stats = {
        "total": len(hosts),
        "online": len(online),
        "busy": len(busy),
        "idle": len(idle),
        "offline": len(hosts) - len(online),
        "pending": pending,
        "gpu_total": len(gpus),
        "gpu_idle": len(gpu_idle),
        "gpu_util_avg": round(sum(gpu_values) / len(gpu_values), 1) if gpu_values else None,
        "cpu_avg": round(sum(cpu_values) / len(cpu_values), 1) if cpu_values else None,
        "gpu_avg": round(sum(gpu_values) / len(gpu_values), 1) if gpu_values else None,
        "mem_used": mem_used,
        "mem_total": mem_total,
    }
    return {
        "generated_at": now,
        "site_name": settings["site_name"],
        "stats": stats,
        "hosts": hosts,
        "events": list_events(12),
        "settings": {
            "report_interval_sec": settings["report_interval_sec"],
            "push_interval_sec": config.PUSH_INTERVAL_SEC,
            "offline_after_sec": settings["offline_after_sec"],
            "default_range": settings["default_range"],
            "cpu_busy_threshold": settings["cpu_busy_threshold"],
            "gpu_busy_threshold": settings["gpu_busy_threshold"],
            "mem_busy_threshold": settings["mem_busy_threshold"],
            "idle_window_min": settings["idle_window_min"],
        },
    }


def list_host_rows(status: str = "approved") -> list:
    if status and status != "all":
        return db.query("SELECT * FROM hosts WHERE status = ? ORDER BY lower(display_name)", (status,))
    return db.query("SELECT * FROM hosts ORDER BY lower(display_name)")


def get_host_row(host_id: str):
    return db.query_one("SELECT * FROM hosts WHERE id = ?", (host_id,))


def host_detail(host_id: str) -> dict | None:
    row = get_host_row(host_id)
    if row is None:
        return None
    settings = get_settings()
    snapshot = _snapshot_for(host_id)
    spark = _sparklines(settings).get(host_id)
    peak_hosts, peak_gpus = _window_peaks(settings, db.now())
    summary = summarize(
        row, snapshot, settings, spark=spark,
        peak_host=peak_hosts.get(host_id), peak_gpus=peak_gpus.get(host_id),
    )
    host = row_to_host(row)
    host.update({
        "address": host["ip"],
        "agent_version": row["agent_version"] or "",
    })
    latest = dict(snapshot.get("metrics") or {}) if snapshot else {}
    if snapshot:
        latest["ts"] = snapshot.get("ts")
    return {
        "host": {**host, **{k: summary[k] for k in (
            "state", "busy", "idle", "uptime", "cpu", "memory", "gpus",
            "gpu_util", "gpu_mem_percent", "gpu_free_mem", "disk_percent",
            "net", "process_count", "last_seen",
        )}},
        "summary": summary,
        "latest": latest,
        "processes": (snapshot or {}).get("processes") or [],
        "gpu_processes": (snapshot or {}).get("gpu_processes") or [],
    }


def get_series(host_id: str, range_key: str = "1h") -> dict:
    if range_key not in config.RANGE_SPEC:
        range_key = "1h"
    window, step = config.RANGE_SPEC[range_key]
    since = db.now() - window
    rows = db.query(
        "SELECT (ts / ?) * ? AS bucket, AVG(cpu) AS cpu, AVG(mem_pct) AS mem_pct, AVG(gpu) AS gpu, "
        "AVG(gpu_mem) AS gpu_mem, AVG(net_rx) AS net_rx, AVG(net_tx) AS net_tx, "
        "AVG(disk_read) AS disk_read, AVG(disk_write) AS disk_write, AVG(temp) AS temp, "
        "AVG(gpu_temp) AS gpu_temp, AVG(mem_used) AS mem_used, AVG(mem_total) AS mem_total "
        "FROM samples WHERE host_id = ? AND ts >= ? GROUP BY bucket ORDER BY bucket",
        (step, step, host_id, since),
    )
    points = []
    for r in rows:
        points.append({
            "ts": int(r["bucket"]),
            "cpu": round(_f(r["cpu"], 0) or 0, 1),
            "mem": round(_f(r["mem_pct"], 0) or 0, 1),
            "gpu": round(_f(r["gpu"]), 1) if r["gpu"] is not None else None,
            "gpu_mem": round(_f(r["gpu_mem"]), 1) if r["gpu_mem"] is not None else None,
            "net_rx": round(_f(r["net_rx"], 0) or 0, 1),
            "net_tx": round(_f(r["net_tx"], 0) or 0, 1),
            "disk_read": round(_f(r["disk_read"], 0) or 0, 1),
            "disk_write": round(_f(r["disk_write"], 0) or 0, 1),
            "temp": round(_f(r["temp"]), 1) if r["temp"] is not None else None,
            "gpu_temp": round(_f(r["gpu_temp"]), 1) if r["gpu_temp"] is not None else None,
            "mem_used": int(_f(r["mem_used"], 0) or 0),
            "mem_total": int(_f(r["mem_total"], 0) or 0),
        })
    return {"host_id": host_id, "range": range_key, "step": step, "points": points}


_METRIC_COLUMN = {"cpu": "cpu", "gpu": "gpu", "mem": "mem_pct", "net": "net_rx + net_tx"}


def get_fleet_series(range_key: str = "1h", metric: str = "cpu", host_ids: list[str] | None = None) -> dict:
    if range_key not in config.RANGE_SPEC:
        range_key = "1h"
    column = _METRIC_COLUMN.get(metric, "cpu")
    window, step = config.RANGE_SPEC[range_key]
    if range_key == "1h":
        step = max(step, 30)
    since = db.now() - window
    params: list[Any] = [step, step, since]
    sql = (
        f"SELECT host_id, (ts / ?) * ? AS bucket, AVG({column}) AS value FROM samples "
        "WHERE ts >= ?"
    )
    if host_ids:
        placeholders = ",".join("?" * len(host_ids))
        sql += f" AND host_id IN ({placeholders})"
        params.extend(host_ids)
    sql += " GROUP BY host_id, bucket ORDER BY bucket"
    rows = db.query(sql, params)
    grouped: dict[str, list] = {}
    for r in rows:
        value = _f(r["value"])
        if value is None:
            continue
        grouped.setdefault(r["host_id"], []).append([int(r["bucket"]), round(value, 1)])
    names = {
        r["id"]: r["display_name"]
        for r in db.query("SELECT id, display_name FROM hosts")
    }
    series = [
        {"host_id": hid, "name": names.get(hid, hid[:8]), "points": points}
        for hid, points in grouped.items()
    ]
    series.sort(key=lambda s: s["name"])
    return {"range": range_key, "step": step, "metric": metric, "series": series}


def get_processes(host_id: str, limit: int = 20, sort: str = "cpu", group_by: str = "process") -> dict:
    row = db.query_one(
        "SELECT data_json FROM proc_snapshots WHERE host_id = ? ORDER BY ts DESC LIMIT 1", (host_id,)
    )
    if not row:
        return {"ts": None, "processes": [], "by_name": []}
    data = _loads(row["data_json"], {})
    processes = data.get("processes") or []
    key = "mem" if sort == "mem" else "cpu"
    processes = sorted(processes, key=lambda p: _f(p.get(key), 0) or 0, reverse=True)
    limit = max(1, min(200, limit))

    aggregated: dict[str, dict] = {}
    for p in processes:
        name = str(p.get("name") or "unknown")
        item = aggregated.setdefault(name, {"name": name, "cpu": 0.0, "mem": 0, "instances": 0})
        item["cpu"] += _f(p.get("cpu"), 0) or 0
        item["mem"] += _i(p.get("mem"))
        item["instances"] += 1
    by_name = sorted(aggregated.values(), key=lambda p: p["mem"], reverse=True)[:30]
    return {
        "ts": data.get("ts"),
        "processes": processes[:limit],
        "by_name": [dict(p, cpu=round(p["cpu"], 1)) for p in by_name],
    }


def get_memory_breakdown(host_id: str) -> dict:
    detail = host_detail(host_id)
    if detail is None:
        return {}
    metrics = detail["latest"]
    total = _i((metrics.get("memory") or {}).get("total"))
    processes = (detail.get("processes") or [])
    aggregated: dict[str, dict] = {}
    for p in processes:
        name = str(p.get("name") or "unknown")
        item = aggregated.setdefault(name, {"name": name, "mem": 0, "instances": 0})
        item["mem"] += _i(p.get("mem"))
        item["instances"] += 1
    items = sorted(aggregated.values(), key=lambda p: p["mem"], reverse=True)
    head = items[:9]
    rest = items[9:]
    used_by_process = sum(p["mem"] for p in items)
    system = max(0, total - used_by_process)
    result = []
    for item in head:
        result.append({
            "name": item["name"],
            "mem": item["mem"],
            "percent": round(item["mem"] / total * 100, 2) if total else 0,
            "instances": item["instances"],
        })
    if rest:
        mem = sum(p["mem"] for p in rest)
        result.append({
            "name": "其他进程",
            "mem": mem,
            "percent": round(mem / total * 100, 2) if total else 0,
            "instances": sum(p["instances"] for p in rest),
        })
    if system > 0:
        result.append({
            "name": "系统与缓存",
            "mem": system,
            "percent": round(system / total * 100, 2) if total else 0,
            "instances": 0,
        })
    return {"ts": metrics.get("ts"), "total": total, "system": system, "items": result}


# ------------------------------------------------------------------ 空闲 GPU


def _gb(value: float | int | None) -> str:
    if not value:
        return "0 GB"
    return f"{value / (1024 ** 3):.1f} GB"


def find_idle_hosts(params: dict) -> dict:
    require_gpu = bool(params.get("require_gpu", True))
    min_free = int(params.get("min_free_gpu_mb", 2048)) * 1024 * 1024
    max_gpu_util = float(params.get("max_gpu_util", 20))
    max_cpu = float(params.get("max_cpu", 80))
    max_mem = float(params.get("max_mem_pct", 85))
    group = str(params.get("group") or "").strip()
    tag = str(params.get("tag") or "").strip()
    limit = max(1, min(50, int(params.get("limit", 5))))

    overview = build_overview()
    idle_window_min = int(overview["settings"].get("idle_window_min", 30))
    idle_window_sec = max(1, idle_window_min) * 60
    now = overview["generated_at"]
    candidates = []
    rejected = 0
    for host in overview["hosts"]:
        if host["state"] != "online":
            continue
        if group and host["group"] != group:
            continue
        if tag and tag not in (host["tags"] or []):
            continue
        if host["busy"]:
            rejected += 1
            continue
        last_busy = host.get("last_busy_at")
        if last_busy and now - last_busy < idle_window_sec:
            rejected += 1
            continue
        gpus = host["gpus"] or []
        if require_gpu and not gpus:
            rejected += 1
            continue
        cpu_value = host["cpu"]["percent"] or 0
        mem_value = host["memory"]["percent"] or 0
        if cpu_value > max_cpu or mem_value > max_mem:
            rejected += 1
            continue

        scored = []
        for g in gpus:
            util = g.get("util")
            # 集显/未知驱动的 GPU 没有利用率数据，不能当作空闲卡参与调度
            if util is None:
                continue
            util = float(util)
            total = g.get("mem_total") or 0
            free = max(0, total - (g.get("mem_used") or 0))
            if require_gpu and (util > max_gpu_util or free < min_free):
                continue
            score = (
                0.45 * (1 - min(util, 100) / 100)
                + 0.35 * (free / total if total else 0)
                + 0.10 * (1 - min(cpu_value, 100) / 100)
                + 0.10 * (1 - min(mem_value, 100) / 100)
            )
            scored.append((score, g, util, free))

        if require_gpu and not scored:
            rejected += 1
            continue

        if scored:
            score, best_gpu, util, free = max(scored, key=lambda x: x[0])
            reasons = [
                f"近 {idle_window_min} 分钟无高负载",
                f"GPU{best_gpu.get('index')} 利用率 {util:.0f}%",
                f"可用显存 {_gb(free)}",
                f"CPU 负载 {cpu_value:.0f}%",
                f"内存占用 {mem_value:.0f}%",
            ]
        else:
            score = (
                0.55 * (1 - min(cpu_value, 100) / 100)
                + 0.45 * (1 - min(mem_value, 100) / 100)
            )
            reasons = [
                f"近 {idle_window_min} 分钟无高负载",
                f"CPU 负载 {cpu_value:.0f}%",
                f"内存占用 {mem_value:.0f}%",
            ]

        candidates.append({
            "host_id": host["id"],
            "display_name": host["display_name"],
            "group": host["group"],
            "state": host["state"],
            "score": round(score, 2),
            "cpu_percent": cpu_value,
            "mem_percent": mem_value,
            "gpus": [
                {
                    "index": g.get("index"), "name": g.get("name"), "util": g.get("util"),
                    "mem_used": g.get("mem_used"), "mem_total": g.get("mem_total"),
                    "free_mem": max(0, (g.get("mem_total") or 0) - (g.get("mem_used") or 0)),
                    "temp": g.get("temp"),
                    "idle": g.get("idle"),
                    "last_active_at": g.get("last_active_at"),
                }
                for g in gpus
            ],
            "reasons": reasons,
        })

    candidates.sort(key=lambda c: c["score"], reverse=True)
    return {
        "generated_at": overview["generated_at"],
        "criteria": {
            "require_gpu": require_gpu, "min_free_gpu_mb": min_free // (1024 * 1024),
            "max_gpu_util": max_gpu_util, "max_cpu": max_cpu, "max_mem_pct": max_mem,
            "group": group or None, "tag": tag or None, "limit": limit,
            "idle_window_min": idle_window_min,
        },
        "candidates": candidates[:limit],
        "rejected": rejected,
    }


# ------------------------------------------------------------------ 管理端


def admin_hosts(status: str = "all") -> list[dict]:
    settings = get_settings()
    rows = list_host_rows(status)
    sparks = _sparklines(settings)
    result = []
    for row in rows:
        summary = summarize(row, _snapshot_for(row["id"]), settings, spark=sparks.get(row["id"]))
        summary.update({
            "token_prefix": row["token_prefix"] or "",
            "created_at": row["created_at"],
            "approved_at": row["approved_at"],
            "note": row["note"] or "",
            "address": row["ip"] or "",
            "agent_version": row["agent_version"] or "",
            "arch": row["arch"] or "",
        })
        result.append(summary)
    return result


def update_host(host_id: str, patch: dict) -> dict | None:
    row = get_host_row(host_id)
    if row is None:
        return None
    fields: list[str] = []
    params: list[Any] = []
    mapping = {
        "display_name": ("display_name", 64),
        "group": ("group_name", 40),
        "owner": ("owner", 40),
        "note": ("note", 200),
    }
    for key, (column, limit) in mapping.items():
        if key in patch and patch[key] is not None:
            fields.append(f"{column} = ?")
            params.append(str(patch[key]).strip()[:limit])
    if "tags" in patch and isinstance(patch["tags"], list):
        tags = [str(t).strip()[:24] for t in patch["tags"] if str(t).strip()][:12]
        fields.append("tags_json = ?")
        params.append(json.dumps(tags, ensure_ascii=False))
    if "status" in patch and patch["status"] in ("pending", "approved", "disabled"):
        fields.append("status = ?")
        params.append(patch["status"])
        if patch["status"] == "approved" and not row["approved_at"]:
            fields.append("approved_at = ?")
            params.append(db.now())
    if not fields:
        return row_to_host(row)
    params.append(host_id)
    db.execute(f"UPDATE hosts SET {', '.join(fields)} WHERE id = ?", params)
    return row_to_host(get_host_row(host_id))


def set_status(host_id: str, status_value: str) -> None:
    if status_value == "approved":
        db.execute(
            "UPDATE hosts SET status = 'approved', approved_at = COALESCE(approved_at, ?) WHERE id = ?",
            (db.now(), host_id),
        )
    else:
        db.execute("UPDATE hosts SET status = ? WHERE id = ?", (status_value, host_id))


def delete_host(host_id: str) -> None:
    db.execute("DELETE FROM samples WHERE host_id = ?", (host_id,))
    db.execute("DELETE FROM gpu_samples WHERE host_id = ?", (host_id,))
    db.execute("DELETE FROM snapshots WHERE host_id = ?", (host_id,))
    db.execute("DELETE FROM proc_snapshots WHERE host_id = ?", (host_id,))
    db.execute("DELETE FROM hosts WHERE id = ?", (host_id,))
    _latest.pop(host_id, None)
    _state.pop(host_id, None)
    _busy.pop(host_id, None)
    _last_busy.pop(host_id, None)
    _gpu_last_active.pop(host_id, None)
    _last_sample.pop(host_id, None)


def create_api_key(name: str) -> dict:
    raw = "hwm_" + security.new_secret(20)
    key_id = security.new_secret(8)
    db.execute(
        "INSERT INTO api_keys (id, name, key_hash, prefix, created_at, enabled) VALUES (?,?,?,?,?,1)",
        (key_id, str(name)[:40] or "未命名密钥", security.sha256_hex(raw), raw[:12], db.now()),
    )
    return {"id": key_id, "name": str(name)[:40] or "未命名密钥", "key": raw, "prefix": raw[:12]}


def list_api_keys() -> list[dict]:
    rows = db.query("SELECT * FROM api_keys ORDER BY created_at DESC")
    return [
        {
            "id": r["id"], "name": r["name"], "prefix": r["prefix"],
            "created_at": r["created_at"], "last_used_at": r["last_used_at"],
            "enabled": bool(r["enabled"]),
        }
        for r in rows
    ]


def delete_api_key(key_id: str) -> None:
    db.execute("DELETE FROM api_keys WHERE id = ?", (key_id,))


def cleanup(settings: dict | None = None) -> None:
    settings = settings or get_settings()
    cutoff = db.now() - int(settings["retention_days"]) * 86400
    db.execute("DELETE FROM samples WHERE ts < ?", (cutoff,))
    db.execute("DELETE FROM gpu_samples WHERE ts < ?", (db.now() - 7 * 86400,))
    db.execute("DELETE FROM events WHERE ts < ?", (db.now() - 90 * 86400,))
    db.execute("DELETE FROM audit WHERE ts < ?", (db.now() - 180 * 86400,))
    db.execute(
        "DELETE FROM proc_snapshots WHERE host_id || ':' || ts NOT IN ("
        "SELECT host_id || ':' || ts FROM ("
        "  SELECT host_id, ts, ROW_NUMBER() OVER (PARTITION BY host_id ORDER BY ts DESC) AS rn "
        "  FROM proc_snapshots) WHERE rn <= 120)"
    )


def database_stats() -> dict:
    size = config.DB_PATH.stat().st_size if config.DB_PATH.exists() else 0
    return {
        "db_size": size,
        "samples": db.scalar("SELECT COUNT(*) FROM samples", default=0),
        "hosts": db.scalar("SELECT COUNT(*) FROM hosts", default=0),
        "events": db.scalar("SELECT COUNT(*) FROM events", default=0),
        "version": config.VERSION,
    }
