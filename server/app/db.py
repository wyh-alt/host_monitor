"""SQLite 访问层：每线程一个连接，WAL 模式，写操作串行化。"""
from __future__ import annotations

import sqlite3
import threading
import time
from typing import Any, Iterable, Sequence

from . import config

_local = threading.local()
write_lock = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS hosts (
    id            TEXT PRIMARY KEY,
    hostname      TEXT NOT NULL,
    display_name  TEXT NOT NULL,
    group_name    TEXT DEFAULT '',
    owner         TEXT DEFAULT '',
    note          TEXT DEFAULT '',
    os            TEXT DEFAULT '',
    os_version    TEXT DEFAULT '',
    arch          TEXT DEFAULT '',
    cpu_model     TEXT DEFAULT '',
    cpu_cores     INTEGER DEFAULT 0,
    cpu_threads   INTEGER DEFAULT 0,
    mem_total     INTEGER DEFAULT 0,
    boot_time     INTEGER DEFAULT 0,
    gpus_json     TEXT DEFAULT '[]',
    disks_json    TEXT DEFAULT '[]',
    ip            TEXT DEFAULT '',
    macs_json     TEXT DEFAULT '[]',
    agent_version TEXT DEFAULT '',
    status        TEXT NOT NULL DEFAULT 'pending',
    tags_json     TEXT DEFAULT '[]',
    token_hash    TEXT,
    token_prefix  TEXT DEFAULT '',
    created_at    INTEGER NOT NULL,
    approved_at   INTEGER,
    last_seen     INTEGER,
    last_report_ts INTEGER,
    last_busy_at  INTEGER,
    gpu_last_active_json TEXT DEFAULT '{}',
    autorun_json  TEXT DEFAULT '{}',
    autorun_at    INTEGER
);

CREATE TABLE IF NOT EXISTS samples (
    host_id    TEXT NOT NULL,
    ts         INTEGER NOT NULL,
    cpu        REAL,
    mem_used   INTEGER,
    mem_total  INTEGER,
    mem_pct    REAL,
    gpu        REAL,
    gpu_mem    REAL,
    gpu_temp   REAL,
    net_rx     REAL,
    net_tx     REAL,
    disk_read  REAL,
    disk_write REAL,
    temp       REAL,
    uptime     INTEGER,
    PRIMARY KEY (host_id, ts)
) WITHOUT ROWID;

CREATE INDEX IF NOT EXISTS idx_samples_ts ON samples (ts);

CREATE TABLE IF NOT EXISTS gpu_samples (
    host_id    TEXT NOT NULL,
    ts         INTEGER NOT NULL,
    gpu_index  INTEGER NOT NULL,
    util       REAL,
    mem_used   INTEGER,
    mem_total  INTEGER,
    temp       REAL,
    PRIMARY KEY (host_id, gpu_index, ts)
);

CREATE INDEX IF NOT EXISTS idx_gpu_samples_ts ON gpu_samples (ts);

CREATE TABLE IF NOT EXISTS snapshots (
    host_id   TEXT PRIMARY KEY,
    ts        INTEGER NOT NULL,
    data_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS proc_snapshots (
    host_id   TEXT NOT NULL,
    ts        INTEGER NOT NULL,
    data_json TEXT NOT NULL,
    PRIMARY KEY (host_id, ts)
);

CREATE TABLE IF NOT EXISTS events (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    ts      INTEGER NOT NULL,
    host_id TEXT,
    level   TEXT NOT NULL,
    kind    TEXT NOT NULL,
    message TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_events_ts ON events (ts);
CREATE INDEX IF NOT EXISTS idx_events_host ON events (host_id);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS api_keys (
    id           TEXT PRIMARY KEY,
    name         TEXT NOT NULL,
    key_hash     TEXT NOT NULL UNIQUE,
    prefix       TEXT NOT NULL,
    created_at   INTEGER NOT NULL,
    last_used_at INTEGER,
    enabled      INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS audit (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    ts     INTEGER NOT NULL,
    actor  TEXT NOT NULL,
    action TEXT NOT NULL,
    target TEXT DEFAULT '',
    detail TEXT DEFAULT ''
);
"""


def connect() -> sqlite3.Connection:
    conn = getattr(_local, "conn", None)
    if conn is not None:
        return conn
    config.ensure_dirs()
    conn = sqlite3.connect(str(config.DB_PATH), timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA busy_timeout=8000")
    conn.execute("PRAGMA foreign_keys=ON")
    _local.conn = conn
    return conn


def init_db() -> None:
    config.ensure_dirs()
    with write_lock:
        conn = connect()
        conn.executescript(SCHEMA)
        columns = {row[1] for row in conn.execute("PRAGMA table_info(hosts)")}
        if "last_busy_at" not in columns:
            conn.execute("ALTER TABLE hosts ADD COLUMN last_busy_at INTEGER")
        if "gpu_last_active_json" not in columns:
            conn.execute("ALTER TABLE hosts ADD COLUMN gpu_last_active_json TEXT DEFAULT '{}'")
        if "autorun_json" not in columns:
            conn.execute("ALTER TABLE hosts ADD COLUMN autorun_json TEXT DEFAULT '{}'")
        if "autorun_at" not in columns:
            conn.execute("ALTER TABLE hosts ADD COLUMN autorun_at INTEGER")
        conn.commit()


def query(sql: str, params: Sequence[Any] = ()) -> list[sqlite3.Row]:
    return list(connect().execute(sql, params).fetchall())


def query_one(sql: str, params: Sequence[Any] = ()) -> sqlite3.Row | None:
    return connect().execute(sql, params).fetchone()


def execute(sql: str, params: Sequence[Any] = ()) -> int:
    """执行写语句，返回受影响行数。"""
    with write_lock:
        conn = connect()
        cur = conn.execute(sql, params)
        conn.commit()
        return cur.rowcount


def executemany(sql: str, rows: Iterable[Sequence[Any]]) -> None:
    with write_lock:
        conn = connect()
        conn.executemany(sql, rows)
        conn.commit()


def scalar(sql: str, params: Sequence[Any] = (), default: Any = None) -> Any:
    row = connect().execute(sql, params).fetchone()
    if row is None or row[0] is None:
        return default
    return row[0]


def now() -> int:
    return int(time.time())
