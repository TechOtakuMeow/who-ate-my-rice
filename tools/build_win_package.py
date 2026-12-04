# -*- coding: utf-8 -*-
"""打 Windows 的两个 zip：免安装版（内置 Python）和精简版（用系统 Python）。

本地用法：
    python tools/build_win_package.py --version v1.0.0 --out releases

CI 里直接调用同一个脚本，保证本地和 Actions 产出的包一模一样。
嵌入式运行时的 zip 会缓存在 .cache/ 下，重复构建不再下载。
"""
import argparse
import os
import shutil
import sys
import urllib.request
import zipfile

# 英文版 Windows 的控制台编码是 cp1252，直接 print 中文会 UnicodeEncodeError。
# GitHub Actions 的 Windows runner 就是这种环境，所以先把输出通道切成 UTF-8。
for _stream in (sys.stdout, sys.stderr):
    try:
        if _stream and _stream.encoding and _stream.encoding.lower().replace("-", "") != "utf8":
            _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

PY_VER = "3.13.14"
PY_URL = "https://www.python.org/ftp/python/%s/python-%s-embed-amd64.zip" % (PY_VER, PY_VER)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

# 两个包都需要的文件
COMMON = [
    "build_dashboard.py",
    "api_cost.py",
    "launcher.py",
    "update_prices.py",
    "pricing.toml",
    "icon.ico",
    "README.md",
    "LICENSE",
]

# 启动器：GBK 编码 + 英文注释，中文只放在 echo 里。
# UTF-8 的 bat 里写中文注释会被 cmd 解析错位，这点踩过坑。
LAUNCHER = r'''@echo off
setlocal
cd /d "%~dp0"

set "PY="
rem 1) Python bundled with WorkBuddy (present if WorkBuddy is installed).
rem    After a WorkBuddy upgrade the old version folder may be removed and the
rem    link under ~/.workbuddy/binaries may go stale, so verify by executing.
for /d %%d in ("%USERPROFILE%\.workbuddy\binaries\python\versions\*") do (
    if exist "%%~d\python.exe" (
        "%%~d\python.exe" -c "import tomllib" >nul 2>nul
        if not errorlevel 1 set "PY=%%~d\python.exe"
    )
)
rem 2) python on PATH. Windows ships a Store stub named python.exe that can be
rem    found by "where" but cannot run, so actually execute a test instead.
if not defined PY (
    python -c "import tomllib" >nul 2>nul
    if not errorlevel 1 set "PY=python"
)
rem 3) nothing usable -> print guidance
if not defined PY (
    echo.
    echo   [没有找到可用的 Python]
    echo.
    echo   这个精简版需要 Python 3.11 或更高版本才能运行。
    echo.
    echo   三种办法，任选一种：
    echo     1. 装 WorkBuddy 客户端 - 它自带 Python，装完这里就能直接用
    echo        如果刚更新过 WorkBuddy，先重开一次客户端再试
    echo     2. 到 https://www.python.org/downloads/ 下载 3.11 或更高版本
    echo        安装时务必勾选 "Add python.exe to PATH"
    echo     3. 改用免安装版（win64 那个 zip），里面已经带了 Python
    echo.
    echo   注意：DeepSeekHarness 自带的是 Node.js，不是 Python，
    echo         去它目录里找不到能用的解释器。
    echo.
    pause
    exit /b 1
)

echo 正在生成面板，请稍候...
"%PY%" "launcher.py"
if errorlevel 1 (
    echo.
    echo   运行出错了，请把上面的信息截图反馈。
    pause
)
endlocal
'''

# 免安装版专用：直接用包里的 python，不再探测系统
LAUNCHER_BUNDLED = r'''@echo off
setlocal
cd /d "%~dp0"
"%~dp0python\python.exe" "%~dp0launcher.py"
if errorlevel 1 (
    echo.
    echo   运行出错了，请把上面的信息截图反馈。
    pause
)
endlocal
'''

TXT_BUNDLED = """Token 用量面板 · 免安装版
================================

1. 双击「启动.bat」
2. 等几秒，浏览器会自动打开面板
3. 想刷新数据，再双击一次

包里带了 Python 运行时，不需要安装任何东西。
卸载等于删掉这个文件夹。

------------------------
它读什么、写什么
------------------------
数据来自 WorkBuddy 的本地会话日志（~/.workbuddy/projects）
和 DeepSeekHarness 的会话缓存（~/.dsh）。装了哪个就读哪个，
两个都装就一起统计，一个都没有会给出提示。

本工具只读日志，不修改、不联网、不上传任何内容。
"""

TXT_SLIM = """Token 用量面板 · 精简版
================================

这个版本不带 Python，需要你电脑上已经有 Python 3.11+。
如果你装过 WorkBuddy，它自带 Python，直接双击「启动.bat」就能用。

1. 双击「启动.bat」
2. 等几秒，浏览器会自动打开面板
3. 想刷新数据，再双击一次

如果提示找不到 Python：
  - 装 WorkBuddy 客户端（自带 Python），或
  - 到 https://www.python.org/downloads/ 下载 3.11+
    安装时勾选 "Add python.exe to PATH"
  - 或者改用免安装版（win64 那个 zip），里面带了 Python

注意：DeepSeekHarness 自带的是 Node.js，不是 Python。

------------------------
它读什么、写什么
------------------------
数据来自 WorkBuddy 的本地会话日志（~/.workbuddy/projects）
和 DeepSeekHarness 的会话缓存（~/.dsh）。装了哪个就读哪个。

本工具只读日志，不修改、不联网、不上传任何内容。
"""


def fetch_runtime(cache_dir):
    """下载嵌入式 Python，已有缓存就直接用。"""
    os.makedirs(cache_dir, exist_ok=True)
    dest = os.path.join(cache_dir, os.path.basename(PY_URL))
    if os.path.isfile(dest) and os.path.getsize(dest) > 5 * 1024 * 1024:
        print("复用缓存的运行时: %s" % dest)
        return dest
    print("下载 %s" % PY_URL)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(PY_URL, timeout=120) as r, open(dest, "wb") as f:
        shutil.copyfileobj(r, f)
    print("完成，%.2f MB" % (os.path.getsize(dest) / 1024 / 1024))
    return dest


def write(path, text, encoding="utf-8"):
    with open(path, "w", encoding=encoding, newline="\r\n") as f:
        f.write(text)


def copy_common(dest_dir):
    for name in COMMON:
        src = os.path.join(ROOT, name)
        if not os.path.isfile(src):
            raise SystemExit("缺少文件: %s" % src)
        shutil.copy2(src, os.path.join(dest_dir, name))


def zip_dir(src_dir, out_path):
    """打包，跳过运行产物和缓存。"""
    skip = {"token_dashboard.html", "_last_run.log"}
    count = 0
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for root, dirs, files in os.walk(src_dir):
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for f in files:
                if f in skip:
                    continue
                full = os.path.join(root, f)
                z.write(full, os.path.relpath(full, os.path.dirname(src_dir)))
                count += 1
    return count


def build_bundled(version, out_dir, cache_dir, build_root):
    """免安装版：脚本 + 嵌入式 Python。"""
    name = "workbuddy-usage-dashboard-%s-win64" % version
    work = os.path.join(build_root, name)
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(os.path.join(work, "python"), exist_ok=True)

    with zipfile.ZipFile(fetch_runtime(cache_dir)) as z:
        z.extractall(os.path.join(work, "python"))

    copy_common(work)
    write(os.path.join(work, "启动.bat"), LAUNCHER_BUNDLED, encoding="gbk")
    write(os.path.join(work, "使用说明.txt"), TXT_BUNDLED, encoding="utf-8-sig")

    out = os.path.join(out_dir, name + ".zip")
    n = zip_dir(work, out)
    print("免安装版: %s（%d 个文件，%.1f MB）" % (os.path.basename(out), n,
                                              os.path.getsize(out) / 1024 / 1024))
    return out


def build_slim(version, out_dir, build_root):
    """精简版：只有脚本，靠系统或 WorkBuddy 自带的 Python。"""
    name = "workbuddy-usage-dashboard-%s-slim" % version
    work = os.path.join(build_root, name)
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work, exist_ok=True)

    copy_common(work)
    # 两个名字指向同一份内容，中文系统用前者，英文系统或命令行用后者
    for bat in ("启动.bat", "start.bat"):
        write(os.path.join(work, bat), LAUNCHER, encoding="gbk")
    write(os.path.join(work, "使用说明.txt"), TXT_SLIM, encoding="utf-8-sig")

    out = os.path.join(out_dir, name + ".zip")
    n = zip_dir(work, out)
    print("精简版: %s（%d 个文件，%.1f KB）" % (os.path.basename(out), n,
                                            os.path.getsize(out) / 1024))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", required=True, help="例如 v1.0.0")
    ap.add_argument("--out", default=os.path.join(ROOT, "releases"))
    ap.add_argument("--cache", default=os.path.join(ROOT, ".cache"))
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    build_root = os.path.join(args.cache, "build")
    os.makedirs(build_root, exist_ok=True)

    a = build_bundled(args.version, args.out, args.cache, build_root)
    b = build_slim(args.version, args.out, build_root)
    print("\n产物：")
    for p in (a, b):
        print("  " + p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
