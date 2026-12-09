"""网页截图与登录态辅助脚本（Playwright + 本机 Chrome）。

用法：
    python tools/shot.py --url http://127.0.0.1:8848/ --out shots/overview.png
    python tools/shot.py --url http://127.0.0.1:8848/admin --out shots/admin.png --login
    python tools/shot.py --url ... --full --width 1440 --height 1000 --wait 2500

--login 会读取 server/data/admin-password.txt 中的初始密码，或使用 --password 指定。
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def read_password() -> str | None:
    path = ROOT / "server" / "data" / "admin-password.txt"
    if not path.exists():
        return None
    text = path.read_text(encoding="utf-8")
    match = re.search(r"初始密码：(\S+)", text)
    return match.group(1) if match else None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--width", type=int, default=1680)
    parser.add_argument("--height", type=int, default=1200)
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--login", action="store_true")
    parser.add_argument("--password", default=None)
    parser.add_argument("--wait", type=int, default=2200)
    parser.add_argument("--selector", default=None, help="等待某个元素出现后再截图")
    args = parser.parse_args()

    from playwright.sync_api import sync_playwright

    base = args.url.split("/admin")[0].rstrip("/")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        context = browser.new_context(
            viewport={"width": args.width, "height": args.height},
            device_scale_factor=1,
        )
        if args.login:
            password = args.password or read_password()
            if not password:
                print("缺少管理员密码：--password 或 server/data/admin-password.txt", file=sys.stderr)
                return 2
            response = context.request.post(f"{base}/api/admin/login", data={"password": password})
            print(f"login: {response.status}")
            if response.status != 200:
                print(response.text(), file=sys.stderr)
                return 3

        page = context.new_page()
        page.set_default_timeout(20000)
        page.goto(args.url, wait_until="networkidle")
        if args.selector:
            page.wait_for_selector(args.selector, state="visible")
        page.wait_for_timeout(args.wait)
        page.screenshot(path=str(out), full_page=args.full)
        print(f"saved {out} ({page.title()})")
        browser.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
