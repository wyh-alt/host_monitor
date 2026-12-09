"""清理演示/测试数据，保留真实被控端。

用法：
    python tools/reset_demo.py --yes          # 删除模拟主机与测试主机及其数据
    python tools/reset_demo.py --yes --events # 同时清空事件与审计日志

仅删除以下对象：
- 备注为「模拟数据源」的主机（simulate_fleet.py 创建）
- 显示名以 NEW-WS- / SMOKE- / PEND- / KEY- / REG- / RESET- 开头的主机
不会触碰其他已登记主机。
"""
from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "server" / "data" / "monitor.db"

PATTERNS = ("NEW-WS-%", "SMOKE-%", "PEND-%", "KEY-%", "REG-%", "RESET-%")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--yes", action="store_true", help="确认执行")
    parser.add_argument("--events", action="store_true", help="同时清空事件与审计日志")
    args = parser.parse_args()
    if not args.yes:
        print("请追加 --yes 确认删除演示数据")
        return 1
    if not DB_PATH.exists():
        print(f"数据库不存在：{DB_PATH}")
        return 1

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conditions = ["note = '模拟数据源'"] + [f"display_name LIKE '{p}'" for p in PATTERNS]
    rows = conn.execute(f"SELECT id, display_name FROM hosts WHERE {' OR '.join(conditions)}").fetchall()
    ids = [row["id"] for row in rows]
    for host_id in ids:
        for table in ("samples", "snapshots", "proc_snapshots"):
            conn.execute(f"DELETE FROM {table} WHERE host_id = ?", (host_id,))
        conn.execute("DELETE FROM hosts WHERE id = ?", (host_id,))
    if args.events:
        conn.execute("DELETE FROM events")
        conn.execute("DELETE FROM audit")
    conn.commit()
    left = conn.execute("SELECT COUNT(*) FROM hosts").fetchone()[0]
    conn.close()
    print(f"已删除 {len(ids)} 台演示/测试主机；剩余 {left} 台真实主机。")
    if args.events:
        print("事件与审计日志已清空。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
