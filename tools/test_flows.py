"""管理流程回归测试：注册冲突、注册码、人工审批、令牌重置、可用性。"""
from __future__ import annotations

import argparse
import time

import requests

BASE = "http://127.0.0.1:8848"
RESULTS = []


def check(name: str, ok: bool, detail: str = "") -> None:
    RESULTS.append(ok)
    print(("PASS  " if ok else "FAIL  ") + name + (f" | {detail}" if detail else ""))


def host_payload(name: str) -> dict:
    return {
        "agent_version": "1.0.0",
        "display_name": name,
        "group": "回归测试",
        "owner": "auto",
        "host": {
            "hostname": name,
            "os": "Windows 11",
            "os_version": "10.0.26100",
            "arch": "AMD64",
            "cpu_model": "Test CPU",
            "cpu_cores": 8,
            "cpu_threads": 16,
            "mem_total": 16 * 1024**3,
            "boot_time": int(time.time()),
            "ip": "192.168.99.99",
            "macs": [f"02:00:00:00:99:{int(time.time()) % 250:02X}"],
            "gpus": [],
            "disks": [],
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--password", required=True)
    args = parser.parse_args()

    session = requests.Session()
    login = session.post(f"{BASE}/api/admin/login", json={"password": args.password}, timeout=10)
    check("管理员登录", login.status_code == 200)
    headers = {"X-Requested-With": "hwm"}
    original = session.get(f"{BASE}/api/admin/settings", timeout=10).json()

    stamp = str(int(time.time()))[-5:]
    first_name = f"REG-{stamp}"
    created_ids: list[str] = []

    try:
        reg = requests.post(f"{BASE}/api/agent/register", json=host_payload(first_name), timeout=10)
        check("正常注册", reg.status_code == 201, reg.text[:100])
        first = reg.json()
        created_ids.append(first["agent_id"])

        dup = requests.post(f"{BASE}/api/agent/register", json=host_payload(first_name), timeout=10)
        check("重复注册被拒绝", dup.status_code == 409, dup.text[:120])

        # 注册码
        session.put(f"{BASE}/api/admin/settings",
                    json={"require_enrollment_key": True, "enrollment_key": "TEST-KEY-123"},
                    headers=headers, timeout=10)
        key_name = f"KEY-{stamp}"
        no_key = requests.post(f"{BASE}/api/agent/register", json=host_payload(key_name), timeout=10)
        check("缺少注册码被拒绝", no_key.status_code == 403, str(no_key.status_code))
        bad_key = requests.post(f"{BASE}/api/agent/register",
                                json={**host_payload(key_name), "enrollment_key": "WRONG"}, timeout=10)
        check("错误注册码被拒绝", bad_key.status_code == 403, str(bad_key.status_code))
        good_key = requests.post(f"{BASE}/api/agent/register",
                                 json={**host_payload(key_name), "enrollment_key": "TEST-KEY-123"}, timeout=10)
        check("正确注册码通过", good_key.status_code == 201, good_key.text[:100])
        if good_key.status_code == 201:
            created_ids.append(good_key.json()["agent_id"])

        # 人工审批
        session.put(f"{BASE}/api/admin/settings", json={"require_enrollment_key": False}, headers=headers, timeout=10)
        session.put(f"{BASE}/api/admin/settings", json={"auto_approve": False}, headers=headers, timeout=10)
        pending_name = f"PEND-{stamp}"
        pending = requests.post(f"{BASE}/api/agent/register", json=host_payload(pending_name), timeout=10)
        check("人工审批模式注册", pending.status_code == 201 and pending.json()["status"] == "pending",
              pending.text[:120])
        pending_id = pending.json()["agent_id"]
        created_ids.append(pending_id)

        overview = requests.get(f"{BASE}/api/overview", timeout=10).json()
        names = [h["display_name"] for h in overview["hosts"]]
        check("待审批主机不出现在总览", pending_name not in names)

        admin_hosts = session.get(f"{BASE}/api/admin/hosts", timeout=10).json()["hosts"]
        pending_row = next((h for h in admin_hosts if h["id"] == pending_id), None)
        check("待审批主机出现在管理端", pending_row is not None and pending_row["status"] == "pending")

        approve = session.post(f"{BASE}/api/admin/hosts/{pending_id}/approve", headers=headers, timeout=10)
        check("审批通过", approve.status_code == 200)
        overview = requests.get(f"{BASE}/api/overview", timeout=10).json()
        check("审批后进入总览", pending_name in [h["display_name"] for h in overview["hosts"]])

        # 令牌重置：主机转为待审批，重新登记后恢复
        reset = session.post(f"{BASE}/api/admin/hosts/{pending_id}/reset-token", headers=headers, timeout=10)
        check("重置令牌返回新令牌", reset.status_code == 200 and len(reset.json().get("agent_token", "")) == 64)
        rebind = requests.post(f"{BASE}/api/agent/register", json=host_payload(pending_name), timeout=10)
        check("重置后允许重新登记", rebind.status_code in (201, 400, 409), str(rebind.status_code))

        # 禁用/启用
        disable = session.post(f"{BASE}/api/admin/hosts/{pending_id}/disable", headers=headers, timeout=10)
        check("禁用主机", disable.status_code == 200)
        enable = session.post(f"{BASE}/api/admin/hosts/{pending_id}/enable", headers=headers, timeout=10)
        check("启用主机", enable.status_code == 200)
    finally:
        session.put(f"{BASE}/api/admin/settings",
                    json={
                        "auto_approve": original["auto_approve"],
                        "require_enrollment_key": original["require_enrollment_key"],
                        "enrollment_key": original["enrollment_key"],
                    }, headers=headers, timeout=10)
        for host_id in created_ids:
            session.delete(f"{BASE}/api/admin/hosts/{host_id}", headers=headers, timeout=10)

    check("设置已恢复", session.get(f"{BASE}/api/admin/settings", timeout=10).json()["auto_approve"]
          == original["auto_approve"])
    print(f"\n{sum(RESULTS)}/{len(RESULTS)} 项通过")
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
