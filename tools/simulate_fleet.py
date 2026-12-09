"""多主机模拟器：用于开发联调、演示与容量测试。

- 通过真实 HTTP 接口注册主机并持续上报，服务端无需任何特殊分支；
- 直接向 SQLite 回填历史样本，让时序图有 24 小时数据；
- 内置 8 种典型主机画像（渲染、训练、仿真、办公、离线）。

用法：
    python tools/simulate_fleet.py                     # 注册并持续上报
    python tools/simulate_fleet.py --hours 48          # 回填 48 小时历史
    python tools/simulate_fleet.py --fresh             # 先删除旧的模拟主机
    python tools/simulate_fleet.py --once              # 只回填历史并上报一次
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sqlite3
import sys
import threading
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "server" / "data" / "monitor.db"
STATE_PATH = ROOT / "tools" / ".sim_state.json"

PROFILES = [
    {
        "key": "render-01", "name": "RENDER-01", "group": "渲染组", "owner": "张工",
        "tags": ["4090", "离线渲染"], "hostname": "WS-RENDER-01",
        "cpu": "Intel(R) Core(TM) i9-14900K", "cores": 24, "threads": 32,
        "mem": 68719476736, "ip": "192.168.1.21", "os": "Windows 11 专业版",
        "gpus": [{"name": "NVIDIA GeForce RTX 4090", "mem": 25769803776}],
        "base_cpu": 38, "base_gpu": 93, "base_mem": 62,
        "procs": ["blender.exe", "cycles_server.exe", "chrome.exe", "explorer.exe",
                  "Code.exe", "Teams.exe"],
        "busy": True,
    },
    {
        "key": "render-02", "name": "RENDER-02", "group": "渲染组", "owner": "李工",
        "tags": ["4080", "离线渲染"], "hostname": "WS-RENDER-02",
        "cpu": "Intel(R) Core(TM) i7-13700K", "cores": 16, "threads": 24,
        "mem": 34359738368, "ip": "192.168.1.22", "os": "Windows 11 专业版",
        "gpus": [{"name": "NVIDIA GeForce RTX 4080", "mem": 17179869184}],
        "base_cpu": 26, "base_gpu": 47, "base_mem": 48,
        "procs": ["blender.exe", "chrome.exe", "AfterFX.exe", "explorer.exe", "WeChat.exe"],
        "busy": False,
    },
    {
        "key": "train-01", "name": "TRAIN-01", "group": "算法组", "owner": "王工",
        "tags": ["4090", "训练"], "hostname": "WS-TRAIN-01",
        "cpu": "AMD Ryzen 9 7950X", "cores": 16, "threads": 32,
        "mem": 137438953472, "ip": "192.168.1.31", "os": "Ubuntu 24.04 LTS",
        "gpus": [{"name": "NVIDIA GeForce RTX 4090", "mem": 25769803776}],
        "base_cpu": 52, "base_gpu": 97, "base_mem": 74,
        "procs": ["python.exe", "python3", "jupyter-lab", "chrome.exe", "sshd", "tmux"],
        "busy": True,
    },
    {
        "key": "train-02", "name": "TRAIN-02", "group": "算法组", "owner": "王工",
        "tags": ["A6000", "训练"], "hostname": "WS-TRAIN-02",
        "cpu": "AMD Ryzen 9 5950X", "cores": 16, "threads": 32,
        "mem": 68719476736, "ip": "192.168.1.32", "os": "Ubuntu 24.04 LTS",
        "gpus": [{"name": "NVIDIA RTX A6000", "mem": 51539607552}],
        "base_cpu": 4, "base_gpu": 2, "base_mem": 18,
        "procs": ["python3", "sshd", "tmux", "chrome.exe"],
        "busy": False,
    },
    {
        "key": "sim-01", "name": "SIM-01", "group": "仿真组", "owner": "陈工",
        "tags": ["3090", "CAE"], "hostname": "WS-SIM-01",
        "cpu": "Intel(R) Xeon(R) W-2295", "cores": 18, "threads": 36,
        "mem": 137438953472, "ip": "192.168.1.41", "os": "Windows 10 专业工作站版",
        "gpus": [{"name": "NVIDIA GeForce RTX 3090", "mem": 25769803776}],
        "base_cpu": 88, "base_gpu": 64, "base_mem": 81,
        "procs": ["ansys.exe", "fluent.exe", "chrome.exe", "explorer.exe", "MATLAB.exe"],
        "busy": True,
    },
    {
        "key": "work-01", "name": "WORK-01", "group": "办公组", "owner": "赵工",
        "tags": ["办公"], "hostname": "WS-WORK-01",
        "cpu": "Intel(R) Core(TM) i5-13500", "cores": 14, "threads": 20,
        "mem": 17179869184, "ip": "192.168.1.51", "os": "Windows 11 专业版",
        "gpus": [{"name": "Intel(R) UHD Graphics 770", "mem": 2147483648, "vendor": "intel"}],
        "base_cpu": 11, "base_gpu": None, "base_mem": 44,
        "procs": ["chrome.exe", "EXCEL.EXE", "WeChat.exe", "explorer.exe", "Teams.exe", "WINWORD.EXE"],
        "busy": False,
    },
    {
        "key": "work-02", "name": "WORK-02", "group": "办公组", "owner": "周工",
        "tags": ["办公", "财务"], "hostname": "WS-WORK-02",
        "cpu": "Intel(R) Core(TM) i5-12400", "cores": 6, "threads": 12,
        "mem": 17179869184, "ip": "192.168.1.52", "os": "Windows 10 专业版",
        "gpus": [],
        "base_cpu": 23, "base_gpu": None, "base_mem": 57,
        "procs": ["chrome.exe", "EXCEL.EXE", "DingTalk.exe", "explorer.exe", "AcroRd32.exe"],
        "busy": False,
    },
    {
        "key": "edge-01", "name": "EDGE-01", "group": "测试组", "owner": "孙工",
        "tags": ["1050Ti", "边缘"], "hostname": "WS-EDGE-01",
        "cpu": "Intel(R) Core(TM) i7-14700K", "cores": 20, "threads": 28,
        "mem": 34359738368, "ip": "192.168.1.61", "os": "Windows 11 专业版",
        "gpus": [{"name": "NVIDIA GeForce GTX 1050 Ti", "mem": 4294967296}],
        "base_cpu": 14, "base_gpu": 6, "base_mem": 39,
        "procs": ["python.exe", "chrome.exe", "explorer.exe", "Code.exe"],
        "busy": False, "offline_after": 45,
    },
]

_lock = threading.Lock()


def load_state() -> dict:
    if STATE_PATH.exists():
        try:
            return json.loads(STATE_PATH.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}
    return {}


def save_state(state: dict) -> None:
    STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def host_meta(profile: dict) -> dict:
    return {
        "hostname": profile["hostname"], "os": profile["os"], "os_version": "10.0.22631",
        "arch": "AMD64", "cpu_model": profile["cpu"], "cpu_cores": profile["cores"],
        "cpu_threads": profile["threads"], "mem_total": profile["mem"],
        "boot_time": int(time.time()) - 86400 * 2,
        "ip": profile["ip"], "macs": [f"02:00:00:00:{random.randint(1, 254):02X}:{random.randint(1, 254):02X}"],
        "gpus": [
            {"index": i, "name": g["name"], "memory_total": g["mem"],
             "vendor": g.get("vendor", "nvidia")}
            for i, g in enumerate(profile["gpus"])
        ],
        "disks": [
            {"device": "C:", "mountpoint": "C:\\", "total": 1024209543168, "fstype": "NTFS"},
            {"device": "D:", "mountpoint": "D:\\", "total": 2048409543168, "fstype": "NTFS"},
        ],
    }


def register(server: str, profile: dict, state: dict, password: str | None) -> dict | None:
    payload = {
        "agent_version": "1.0.0", "display_name": profile["name"], "group": profile["group"],
        "owner": profile["owner"], "note": "模拟数据源", "host": host_meta(profile),
    }
    res = requests.post(f"{server}/api/agent/register", json=payload, timeout=10)
    if res.status_code == 201:
        data = res.json()
        state[profile["key"]] = {"id": data["agent_id"], "token": data["agent_token"]}
        print(f"  注册 {profile['name']:<10} 完成")
        return data
    if res.status_code == 409 and password:
        print(f"  主机 {profile['name']} 已存在，尝试重置令牌…")
        session = requests.Session()
        login = session.post(f"{server}/api/admin/login", json={"password": password}, timeout=5)
        if login.status_code != 200:
            print("  管理员登录失败，无法重置")
            return None
        hosts = session.get(f"{server}/api/admin/hosts", timeout=5).json()["hosts"]
        target = next((h for h in hosts if h["display_name"] == profile["name"]), None)
        if not target:
            return None
        session.post(f"{server}/api/admin/hosts/{target['id']}/reset-token",
                     headers={"X-Requested-With": "hwm"}, timeout=5)
        res = requests.post(f"{server}/api/agent/register", json=payload, timeout=10)
        if res.status_code == 201:
            data = res.json()
            state[profile["key"]] = {"id": data["agent_id"], "token": data["agent_token"]}
            session.post(f"{server}/api/admin/hosts/{data['agent_id']}/approve",
                         headers={"X-Requested-With": "hwm"}, timeout=5)
            print(f"  重新登记 {profile['name']} 完成")
            return data
    print(f"  注册失败 {profile['name']}: {res.status_code} {res.text[:120]}")
    return None


def proc_list(profile: dict, cpu: float, mem_used: int) -> list[dict]:
    rnd = random.Random(f"{profile['key']}-{int(time.time() // 30)}")
    names = profile["procs"]
    weights = [rnd.random() + 0.2 for _ in names]
    total = sum(weights)
    processes = []
    for index, (name, weight) in enumerate(zip(names, weights)):
        share = weight / total
        processes.append({
            "pid": 1000 + index * 137 + profile["cores"],
            "name": name,
            "cpu": round(cpu * share * 6 + rnd.random() * 2, 1),
            "mem": int(mem_used * share * 0.82),
            "user": profile["owner"],
            "exe": f"C:\\Program Files\\{name}",
        })
    processes.append({
        "pid": 4, "name": "System", "cpu": round(cpu * 0.06, 1),
        "mem": int(mem_used * 0.04), "user": "SYSTEM", "exe": "",
    })
    return processes


def build_metrics(profile: dict, phase: float) -> dict:
    rnd = random.Random(int(time.time() // 5) * 7 + hash(profile["key"]) % 1000)
    wave = math.sin(phase / 90.0) * 0.5 + math.sin(phase / 23.0) * 0.2
    cpu = max(1.0, min(99.5, profile["base_cpu"] + wave * 10 + rnd.uniform(-4, 4)))
    mem_pct = max(8.0, min(96.0, profile["base_mem"] + wave * 4 + rnd.uniform(-2, 2)))
    mem_total = profile["mem"]
    mem_used = int(mem_total * mem_pct / 100)
    gpus = []
    for i, gpu in enumerate(profile["gpus"]):
        if profile["base_gpu"] is None:
            gpus.append({
                "index": i, "name": gpu["name"], "vendor": gpu.get("vendor", "intel"),
                "util": None, "mem_used": int(gpu["mem"] * 0.12), "mem_total": gpu["mem"],
                "mem_percent": 12.0, "temp": None, "power_w": None, "fan_percent": None,
                "encoder": 0, "decoder": 0,
            })
            continue
        util = max(0.0, min(100.0, profile["base_gpu"] + wave * 6 + rnd.uniform(-3, 3)))
        mem_gpu_pct = min(97.0, 8 + util * 0.72 + rnd.uniform(-2, 2)) if util > 5 else 6.0
        gpus.append({
            "index": i, "name": gpu["name"], "vendor": gpu.get("vendor", "nvidia"),
            "util": round(util, 1),
            "mem_used": int(gpu["mem"] * mem_gpu_pct / 100),
            "mem_total": gpu["mem"], "mem_percent": round(mem_gpu_pct, 1),
            "temp": round(34 + util * 0.36 + rnd.uniform(-2, 2), 1),
            "power_w": round(18 + util * 2.6 + rnd.uniform(-5, 5), 1),
            "fan_percent": round(min(100, 28 + util * 0.62), 1),
            "encoder": 0, "decoder": 0,
        })
    read = 1024 * (5 + rnd.random() * 400) * (3 if profile["busy"] else 1)
    write = 1024 * (10 + rnd.random() * 900) * (4 if profile["busy"] else 1)
    return {
        "cpu": {
            "percent": round(cpu, 1),
            "per_core": [round(max(0, min(100, cpu + rnd.uniform(-25, 25))), 1)
                         for _ in range(min(profile["threads"], 32))],
            "freq_mhz": 4200 + int(rnd.random() * 900),
            "temp_c": round(42 + cpu * 0.32 + rnd.uniform(-2, 2), 1),
        },
        "memory": {
            "total": mem_total, "used": mem_used, "available": mem_total - mem_used,
            "percent": round(mem_pct, 1),
            "swap_total": 8589934592, "swap_used": int(8589934592 * min(0.7, mem_pct / 160)),
        },
        "gpus": gpus,
        "disks": [
            {"device": "C:", "mountpoint": "C:\\", "total": 1024209543168,
             "used": 512000000000 + int(rnd.random() * 100000000000), "percent": 52.4,
             "read_bps": read, "write_bps": write, "fstype": "NTFS"},
            {"device": "D:", "mountpoint": "D:\\", "total": 2048409543168,
             "used": 1200000000000 + int(rnd.random() * 200000000000), "percent": 61.8,
             "read_bps": read * 0.4, "write_bps": write * 0.6, "fstype": "NTFS"},
        ],
        "disk_io": {"read_bps": read, "write_bps": write},
        "network": {
            "rx_bps": round(12000 + rnd.random() * 900000, 1) if profile["busy"] else round(800 + rnd.random() * 30000, 1),
            "tx_bps": round(4000 + rnd.random() * 200000, 1) if profile["busy"] else round(300 + rnd.random() * 9000, 1),
            "interfaces": [{"name": "以太网", "rx_bps": 1200.0, "tx_bps": 800.0, "ip": profile["ip"]}],
        },
        "system": {
            "uptime": 86400 * 2 + int(time.time() % 86400),
            "process_count": 180 + int(rnd.random() * 80),
            "thread_count": 2200 + int(rnd.random() * 900),
            "boot_time": int(time.time()) - 86400 * 2,
            "top_cpu_process": profile["procs"][0],
        },
    }


def seed_history(hours: int) -> None:
    if not DB_PATH.exists():
        print("数据库不存在，跳回历史回填")
        return
    state = load_state()
    now = int(time.time())
    conn = sqlite3.connect(str(DB_PATH), timeout=30)
    try:
        for profile in PROFILES:
            entry = state.get(profile["key"])
            if not entry:
                continue
            rows = []
            # 近 2 小时用 15 秒粒度，更早用 60 秒粒度
            for age in range(hours * 3600, 0, -60):
                if age < 7200:
                    continue
                rows.append((age, 60))
            for age in range(min(7200, hours * 3600), 0, -15):
                rows.append((age, 15))
            conn.execute("DELETE FROM samples WHERE host_id = ?", (entry["id"],))
            samples = []
            for age, step in rows:
                ts = ((now - age) // step) * step
                phase = (now - age) % 86400 / 3600.0
                # 业务时段负载更高，凌晨回落
                day_factor = 0.72 + 0.28 * math.sin((phase - 7) / 24 * 2 * math.pi)
                wave = math.sin(age / 900.0) * 8 + math.sin(age / 260.0) * 3
                base_cpu = profile["base_cpu"] * day_factor
                base_gpu = (profile["base_gpu"] or 0) * day_factor
                cpu = max(1, min(99, base_cpu + wave * 0.6 + random.uniform(-4, 4)))
                mem = max(6, min(96, profile["base_mem"] + wave * 0.4 + random.uniform(-2, 2)))
                gpu = max(0, min(100, base_gpu + wave + random.uniform(-3, 3))) if profile["base_gpu"] is not None else None
                # 最后 1 小时向实时生成器的基线过渡，避免历史与实时数据在图上出现断崖
                if age < 3600:
                    phase_now = (now - age) % 86400
                    live_wave = math.sin((now - age) / 90.0) * 0.5 + math.sin((now - age) / 23.0) * 0.2
                    weight = 1 - age / 3600
                    live_cpu = profile["base_cpu"] + live_wave * 10
                    live_mem = profile["base_mem"] + live_wave * 4
                    live_gpu = (profile["base_gpu"] or 0) + live_wave * 6
                    cpu = (1 - weight) * cpu + weight * live_cpu
                    mem = (1 - weight) * mem + weight * live_mem
                    if gpu is not None:
                        gpu = (1 - weight) * gpu + weight * live_gpu
                gpu_mem = min(96, 8 + gpu * 0.72) if gpu is not None else None
                if profile["busy"]:
                    net_rx, net_tx = random.uniform(12000, 900000), random.uniform(4000, 200000)
                    disk_read, disk_write = random.uniform(15000, 1200000), random.uniform(30000, 4900000)
                else:
                    net_rx, net_tx = random.uniform(800, 30000), random.uniform(300, 9000)
                    disk_read, disk_write = random.uniform(5000, 400000), random.uniform(10000, 900000)
                samples.append((
                    entry["id"], ts, round(cpu, 1), int(profile["mem"] * mem / 100),
                    profile["mem"], round(mem, 1), round(gpu, 1) if gpu is not None else None,
                    round(gpu_mem, 1) if gpu_mem is not None else None,
                    round(34 + (gpu or 0) * 0.36, 1) if gpu is not None else None,
                    net_rx, net_tx, disk_read, disk_write,
                    round(42 + cpu * 0.32, 1), 86400 * 2 + (now - ts),
                ))
            conn.executemany(
                "INSERT OR REPLACE INTO samples (host_id, ts, cpu, mem_used, mem_total, mem_pct, gpu, "
                "gpu_mem, gpu_temp, net_rx, net_tx, disk_read, disk_write, temp, uptime) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                samples,
            )
            print(f"  回填 {profile['name']:<10} {len(samples)} 条样本")
        conn.commit()
    finally:
        conn.close()


class Reporter(threading.Thread):
    def __init__(self, server: str, profile: dict, entry: dict, stop_event: threading.Event):
        super().__init__(daemon=True)
        self.server = server
        self.profile = profile
        self.entry = entry
        self.stop_event = stop_event
        self.session = requests.Session()

    def run(self) -> None:
        started = time.time()
        offline_after = self.profile.get("offline_after")
        while not self.stop_event.is_set():
            if offline_after and time.time() - started > offline_after:
                return
            phase = time.time()
            metrics = build_metrics(self.profile, phase)
            mem_used = metrics["memory"]["used"]
            payload = {
                "agent_id": self.entry["id"], "agent_version": "1.0.0",
                "timestamp": int(time.time()), "metrics": metrics,
                "processes": proc_list(self.profile, metrics["cpu"]["percent"], mem_used),
                "gpu_processes": [
                    {"pid": 1200, "name": self.profile["procs"][0], "gpu_index": 0,
                     "mem": int(metrics["gpus"][0]["mem_used"] * 0.8)}
                ] if metrics["gpus"] else [],
            }
            try:
                self.session.post(
                    f"{self.server}/api/agent/report", json=payload,
                    headers={"X-Agent-Token": self.entry["token"]}, timeout=8,
                )
            except requests.RequestException:
                pass
            self.stop_event.wait(5)


def ensure_pending_host(server: str, password: str | None) -> None:
    """临时关闭自动审批，制造一台待审批主机，便于管理端演示。"""
    if not password:
        return
    session = requests.Session()
    if session.post(f"{server}/api/admin/login", json={"password": password}, timeout=5).status_code != 200:
        return
    headers = {"X-Requested-With": "hwm"}
    hosts = session.get(f"{server}/api/admin/hosts", timeout=5).json()["hosts"]
    if any(h["display_name"] == "NEW-WS-07" and h["status"] == "pending" for h in hosts):
        return
    session.put(f"{server}/api/admin/settings", json={"auto_approve": False}, headers=headers, timeout=5)
    try:
        requests.post(f"{server}/api/agent/register", json={
            "agent_version": "1.0.0", "display_name": "NEW-WS-07", "group": "新入职",
            "owner": "待分配", "note": "新到货工作站，等待审批",
            "host": {
                "hostname": "NEW-WS-07", "os": "Windows 11 专业版", "os_version": "10.0.26100",
                "arch": "AMD64", "cpu_model": "Intel(R) Core(TM) i7-14700", "cpu_cores": 20,
                "cpu_threads": 28, "mem_total": 34359738368, "boot_time": int(time.time()),
                "ip": "192.168.1.71", "macs": ["02:00:00:00:AA:07"],
                "gpus": [{"index": 0, "name": "NVIDIA GeForce RTX 4070", "memory_total": 12884901888,
                          "vendor": "nvidia"}],
                "disks": [{"device": "C:", "mountpoint": "C:\\", "total": 1024209543168, "fstype": "NTFS"}],
            },
        }, timeout=10)
    finally:
        session.put(f"{server}/api/admin/settings", json={"auto_approve": True}, headers=headers, timeout=5)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--server", default="http://127.0.0.1:8848")
    parser.add_argument("--hours", type=int, default=24)
    parser.add_argument("--password", default=None, help="管理员密码，用于重置/演示待审批主机")
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--no-history", action="store_true")
    args = parser.parse_args()
    server = args.server.rstrip("/")

    try:
        requests.get(f"{server}/healthz", timeout=5)
    except requests.RequestException:
        print(f"服务端不可达：{server}")
        return 1

    state = load_state()
    print("注册模拟主机…")
    for profile in PROFILES:
        if profile["key"] in state:
            continue
        register(server, profile, state, args.password)
    save_state(state)

    if not args.no_history:
        print(f"回填最近 {args.hours} 小时历史…")
        seed_history(args.hours)

    ensure_pending_host(server, args.password)

    if args.once:
        for profile in PROFILES:
            entry = state.get(profile["key"])
            if not entry:
                continue
            payload = {
                "agent_id": entry["id"], "agent_version": "1.0.0", "timestamp": int(time.time()),
                "metrics": build_metrics(profile, time.time()),
                "processes": proc_list(profile, profile["base_cpu"], int(profile["mem"] * profile["base_mem"] / 100)),
                "gpu_processes": [],
            }
            requests.post(f"{server}/api/agent/report", json=payload,
                          headers={"X-Agent-Token": entry["token"]}, timeout=10)
        print("已上报一轮快照")
        return 0

    stop_event = threading.Event()
    threads = []
    for profile in PROFILES:
        entry = state.get(profile["key"])
        if not entry:
            continue
        thread = Reporter(server, profile, entry, stop_event)
        thread.start()
        threads.append(thread)
    print(f"已启动 {len(threads)} 台模拟主机，每 5 秒上报。Ctrl+C 结束。")
    try:
        while True:
            time.sleep(2)
    except KeyboardInterrupt:
        pass
    finally:
        stop_event.set()
    return 0


if __name__ == "__main__":
    sys.exit(main())
