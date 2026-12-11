# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置：产出自带解释器的单文件可执行程序。

本地用法（在仓库根目录）：
    python -m PyInstaller --clean --noconfirm tools/build.spec

产物：dist/who-ate-my-rice

只服务 Linux / macOS。Windows 版走 packaging/win/ 下的轻量版与完整版，
不用这个 spec（那边靠 packaging 里的 .bat 找 Python，机制完全不同）。

源码只有一份，在 ../src/：pricing.toml 从那里取，
所以 spec 放在 tools/ 下也要把那条路径加进 pathex。
"""
from pathlib import Path

HERE = Path(SPECPATH)
SCRIPTS = HERE.parent / "src"

a = Analysis(
    [str(HERE / "pyinstaller_entry.py")],
    pathex=[str(SCRIPTS)],
    binaries=[],
    # pricing.toml 不是 py 模块，PyInstaller 不会自动收集，必须显式带上，
    # 运行时由 build_dashboard._src_dir() 从 _MEIPASS 里读到。
    datas=[(str(SCRIPTS / "pricing.toml"), ".")],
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
    name="who-ate-my-rice",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
)
