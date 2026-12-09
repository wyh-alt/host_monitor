"""生成 ``agent/assets/hwm.ico``（构建脚本调用）。

图标与托盘使用同一套几何图形，保证 exe、安装包、托盘三处视觉一致。
"""

from __future__ import annotations

from pathlib import Path

from hwm_agent.icon import write_ico


def main() -> int:
    target = Path(__file__).resolve().parent / "assets" / "hwm.ico"
    write_ico(target)
    size = target.stat().st_size
    print(f"图标已生成：{target}（{size} 字节）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
