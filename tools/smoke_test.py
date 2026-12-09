"""服务端端到端冒烟测试。

用法：python tools/smoke_test.py --server http://127.0.0.1:8848 \
          --password <管理密码> --api-key <只读密钥>

覆盖：健康检查、管理登录、被控端注册/上报、总览、单机、时序、进程、
内存构成、Agent 只读 API、权限校验、WebSocket 推送、清理测试主机。
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time

import requests

RESULTS: list[tuple[bool, str, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((ok, name, detail))
    print(("PASS  " if ok else "FAIL  ") + name + (f"  | {detail}" if detail else ""))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--server", default="http://127.0.0.1:8848")
    parser.add_argument("--password", required=True)
    parser.add_argument("--api-key", required=True)
    parser.add_argument("--keep", action="store_true", help="保留测试主机")
    args = parser.parse_args()
    base = args.server.rstrip("/")

    health = requests.get(f"{base}/healthz", timeout=5)
    check("健康检查", health.status_code == 200 and health.json().get("ok") is True)

    bad = requests.post(f"{base}/api/admin/login", json={"password": "definitely-wrong"}, timeout=5)
    check("错误口令被拒绝", bad.status_code == 401, str(bad.status_code))

    session = requests.Session()
    login = session.post(f"{base}/api/admin/login", json={"password": args.password}, timeout=5)
    check("管理员登录", login.status_code == 200, login.text[:120])
    sess = session.get(f"{base}/api/admin/session", timeout=5).json()
    check("会话有效", sess.get("authenticated") is True)

    hostname = f"SMOKE-{int(time.time()) % 100000}"
    reg = requests.post(f"{base}/api/agent/register", json={
        "agent_version": "1.0.0",
        "display_name": hostname,
        "group": "测试组",
        "owner": "自动测试",
        "note": "临时测试主机",
        "host": {
            "hostname": hostname, "os": "Windows 11 专业版", "os_version": "10.0.26100",
            "arch": "AMD64", "cpu_model": "Intel Core i9-14900K", "cpu_cores": 24,
            "cpu_threads": 32, "mem_total": 68719476736, "boot_time": int(time.time()) - 3600,
            "ip": "127.0.0.1", "macs": ["02:00:00:00:00:01"],
            "gpus": [{"index": 0, "name": "NVIDIA GeForce RTX 4090", "memory_total": 25769803776,
                      "vendor": "nvidia"}],
            "disks": [{"device": "C:", "mountpoint": "C:\\", "total": 1024209543168, "fstype": "NTFS"}],
        },
    }, timeout=10)
    check("被控端注册", reg.status_code == 201, reg.text[:160])
    reg_data = reg.json()
    agent_id = reg_data.get("agent_id", "")
    token = reg_data.get("agent_token", "")
    check("注册返回令牌", bool(agent_id and token))

    metrics = {
        "cpu": {"percent": 42.5, "per_core": [30.0, 55.0], "freq_mhz": 5200, "temp_c": 61.0},
        "memory": {"total": 68719476736, "used": 24696061952, "available": 44023414784,
                   "percent": 35.9, "swap_total": 8589934592, "swap_used": 1073741824},
        "gpus": [{"index": 0, "name": "NVIDIA GeForce RTX 4090", "vendor": "nvidia", "util": 5,
                  "mem_used": 2147483648, "mem_total": 25769803776, "mem_percent": 8.3,
                  "temp": 43, "power_w": 38.0, "fan_percent": 32, "encoder": 0, "decoder": 0}],
        "disks": [{"device": "C:", "mountpoint": "C:\\", "total": 1024209543168,
                   "used": 512000000000, "percent": 50.0, "read_bps": 102400, "write_bps": 204800,
                   "fstype": "NTFS"}],
        "disk_io": {"read_bps": 102400, "write_bps": 204800},
        "network": {"rx_bps": 1200.5, "tx_bps": 800.2,
                    "interfaces": [{"name": "以太网", "rx_bps": 1200.5, "tx_bps": 800.2,
                                    "ip": "127.0.0.1"}]},
        "system": {"uptime": 3600, "process_count": 231, "thread_count": 3120,
                   "boot_time": int(time.time()) - 3600, "top_cpu_process": "blender.exe"},
    }
    processes = [
        {"pid": 100, "name": "blender.exe", "cpu": 320.5, "mem": 2147483648,
         "user": "zhang", "exe": "C:\\Blender\\blender.exe"},
        {"pid": 200, "name": "chrome.exe", "cpu": 12.0, "mem": 1073741824,
         "user": "zhang", "exe": "C:\\Chrome\\chrome.exe"},
    ]
    payload = {
        "agent_id": agent_id, "agent_version": "1.0.0", "timestamp": int(time.time()),
        "metrics": metrics, "processes": processes,
        "gpu_processes": [{"pid": 100, "name": "blender.exe", "gpu_index": 0, "mem": 2147483648}],
    }
    rep = requests.post(f"{base}/api/agent/report", json=payload,
                        headers={"X-Agent-Token": token}, timeout=10)
    check("被控端上报", rep.status_code == 200 and rep.json().get("ok") is True, rep.text[:160])

    bad_rep = requests.post(f"{base}/api/agent/report", json=payload,
                            headers={"X-Agent-Token": "wrong"}, timeout=5)
    check("错误令牌被拒绝", bad_rep.status_code == 401, str(bad_rep.status_code))

    overview = requests.get(f"{base}/api/overview", timeout=10).json()
    names = [h["display_name"] for h in overview.get("hosts", [])]
    check("总览包含上报主机", hostname in names, f"共 {len(names)} 台")
    target = next((h for h in overview["hosts"] if h["display_name"] == hostname), None)
    check("主机在线状态", bool(target and target["state"] == "online"))
    check("GPU 聚合正确", bool(target and target["gpu_util"] == 5), str(target and target["gpu_util"]))

    detail = requests.get(f"{base}/api/hosts/{agent_id}", timeout=10).json()
    check("单机详情", detail.get("host", {}).get("display_name") == hostname)
    check("进程快照", len(detail.get("processes", [])) == 2)

    series = requests.get(f"{base}/api/hosts/{agent_id}/series?range=1h", timeout=10).json()
    check("单机时序", isinstance(series.get("points"), list))
    fleet = requests.get(f"{base}/api/fleet/series?range=1h&metric=cpu", timeout=10).json()
    check("整队时序", len(fleet.get("series", [])) >= 1)

    procs = requests.get(f"{base}/api/hosts/{agent_id}/processes?limit=5", timeout=10).json()
    check("进程接口", len(procs.get("by_name", [])) == 2)
    breakdown = requests.get(f"{base}/api/hosts/{agent_id}/memory-breakdown", timeout=10).json()
    check("内存构成", any(i["name"] == "blender.exe" for i in breakdown.get("items", [])))

    headers = {"X-Api-Key": args.api_key}
    no_key = requests.get(f"{base}/api/v1/fleet/hosts", timeout=5)
    check("Agent API 拒绝无密钥", no_key.status_code == 401, str(no_key.status_code))
    api_hosts = requests.get(f"{base}/api/v1/fleet/hosts", headers=headers, timeout=10)
    check("Agent API 主机列表", api_hosts.status_code == 200 and api_hosts.json()["count"] >= 1)
    idle = requests.get(f"{base}/api/v1/fleet/idle", headers=headers,
                        params={"min_free_gpu_mb": 1024, "max_gpu_util": 20}, timeout=10)
    idle_data = idle.json()
    check("空闲 GPU 查询", idle.status_code == 200 and len(idle_data.get("candidates", [])) >= 1)
    cand = next((c for c in idle_data.get("candidates", []) if c["host_id"] == agent_id), None)
    check("空闲评分与理由", bool(cand and 0 <= cand["score"] <= 1 and cand["reasons"]))
    meta = requests.get(f"{base}/api/v1/meta", headers=headers, timeout=5).json()
    check("Agent API 自描述", len(meta.get("tools", [])) >= 5)

    admin_hosts = session.get(f"{base}/api/admin/hosts", timeout=10).json()
    check("管理端主机列表", any(h["id"] == agent_id for h in admin_hosts.get("hosts", [])))
    csrf = session.patch(f"{base}/api/admin/hosts/{agent_id}", json={"owner": "x"}, timeout=5)
    check("管理端缺少 CSRF 头被拒绝", csrf.status_code == 403, str(csrf.status_code))
    patched = session.patch(f"{base}/api/admin/hosts/{agent_id}",
                            json={"owner": "测试负责人", "tags": ["4090", "测试"]},
                            headers={"X-Requested-With": "hwm"}, timeout=5)
    check("管理端编辑主机", patched.status_code == 200)
    settings = session.get(f"{base}/api/admin/settings", timeout=5).json()
    check("读取系统设置", settings.get("report_interval_sec") == 5)

    async def ws_check() -> bool:
        import websockets
        async with websockets.connect(f"{base.replace('http', 'ws')}/ws/live") as ws:
            message = json.loads(await asyncio.wait_for(ws.recv(), timeout=8))
            return message.get("type") == "snapshot" and "hosts" in message

    try:
        check("WebSocket 实时推送", asyncio.run(ws_check()))
    except Exception as exc:                        # noqa: BLE001
        check("WebSocket 实时推送", False, str(exc)[:160])

    if not args.keep:
        deleted = session.delete(f"{base}/api/admin/hosts/{agent_id}",
                                 headers={"X-Requested-With": "hwm"}, timeout=5)
        check("清理测试主机", deleted.status_code == 200)

    failed = [r for r in RESULTS if not r[0]]
    print("\n" + "-" * 60)
    print(f"共 {len(RESULTS)} 项，通过 {len(RESULTS) - len(failed)}，失败 {len(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
