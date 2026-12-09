# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置：hwm-server.exe（内含前端构建产物）。"""
import os
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH)
WEB_DIST = ROOT.parent / "web" / "dist"
if not WEB_DIST.exists():
    raise SystemExit("缺少 web/dist，请先在 web/ 执行 pnpm build")

hidden = []
for package in ("uvicorn", "fastapi", "starlette", "websockets", "pydantic", "anyio"):
    hidden += collect_submodules(package)

a = Analysis(
    [str(ROOT / "hwm_server_entry.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=[(str(WEB_DIST), "web/dist")],
    hiddenimports=hidden,
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "numpy", "PIL", "pytest"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="hwm-server",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=str(ROOT / "app" / "assets" / "server.ico") if (ROOT / "app" / "assets" / "server.ico").exists() else None,
)
