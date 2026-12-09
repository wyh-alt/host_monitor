"""PyInstaller 入口脚本（也便于直接 ``python run_agent.py --tray`` 调试）。

不放在包内是为了让 ``python -m hwm_agent`` 与打包后的单文件 exe 行为一致：
两者都把 ``agent/`` 加入 ``sys.path``，从而能用绝对导入访问 ``hwm_agent`` 包。
"""

from __future__ import annotations

import sys

from hwm_agent.__main__ import main

if __name__ == "__main__":
    raise SystemExit(main())
