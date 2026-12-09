# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置：单文件、无控制台、带图标。

构建：``pwsh -File build_agent.ps1``（内部执行 ``python -m PyInstaller hwm-agent.spec``）。
产物：``dist/hwm-agent.exe``。
"""

from pathlib import Path

BASE = Path(SPECPATH)

# 动态导入 / 单文件模式下常被漏掉的模块
HIDDEN_IMPORTS = [
    "pynvml",
    "pystray._win32",
    "pystray._base",
    "PIL.Image",
    "PIL.ImageDraw",
    "PIL.ImageTk",
    "tkinter",
    "tkinter.ttk",
    "tkinter.messagebox",
    "tkinter.filedialog",
    "win32pipe",
    "win32file",
    "win32event",
    "win32api",
    "win32con",
]

# 明确排除的重量级库，控制体积与启动时间
EXCLUDES = [
    "numpy",
    "pandas",
    "matplotlib",
    "scipy",
    "PyQt5",
    "PyQt6",
    "PySide2",
    "PySide6",
    "IPython",
    "jupyter",
    "pytest",
    "setuptools",
    "pip",
    "wheel",
]

a = Analysis(
    ["run_agent.py"],
    pathex=[str(BASE)],
    binaries=[],
    datas=[(str(BASE / "assets" / "hwm.ico"), "assets")],
    hiddenimports=HIDDEN_IMPORTS,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=EXCLUDES,
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="hwm-agent",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(BASE / "assets" / "hwm.ico"),
    version=str(BASE / "version_info.txt"),
)
