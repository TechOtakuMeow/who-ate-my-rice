# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置：产出自带解释器的单文件可执行程序。

本地用法（在项目根目录）：
    python -m PyInstaller --clean --noconfirm build.spec

产物：dist/workbuddy-usage-dashboard

只服务 Linux / macOS。Windows 版仍走 releases/ 下的精简版与免安装版，
不用这个 spec（那边靠 launch.bat 找 Python，机制完全不同）。
"""
from pathlib import Path

HERE = Path(SPECPATH)

a = Analysis(
    [str(HERE / "wb_entry.py")],
    pathex=[str(HERE)],
    binaries=[],
    # pricing.toml 不是 py 模块，PyInstaller 不会自动收集，必须显式带上，
    # 运行时由 build_dashboard._src_dir() 从 _MEIPASS 里读到。
    datas=[(str(HERE / "pricing.toml"), ".")],
    hiddenimports=[],
    hookspath=[],
    runtime_hooks=[],
    # 与统计无关的模块，排掉能压一些体积
    excludes=["tkinter", "unittest", "pydoc", "doctest", "test", "lib2to3"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="workbuddy-usage-dashboard",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
)
