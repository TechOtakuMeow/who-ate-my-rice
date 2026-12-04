# -*- coding: utf-8 -*-
"""刷新面板数据并打开浏览器。由 打开并刷新.bat 以无窗口方式调用。"""
import os
import subprocess
import sys
import webbrowser
from pathlib import Path

BASE = Path(__file__).resolve().parent
SCRIPT = BASE / "build_dashboard.py"
HTML = BASE / "token_dashboard.html"
LOG = BASE / "_last_run.log"


def find_python():
    """优先用同目录自带的 Python（绿色版），其次 WorkBuddy 自带的，最后当前解释器。"""
    bundled = BASE / "python" / "python.exe"
    if bundled.is_file():
        return str(bundled)
    root = Path.home() / ".workbuddy" / "binaries" / "python" / "versions"
    if root.is_dir():
        for d in sorted(root.iterdir(), reverse=True):
            p = d / "python.exe"
            if p.is_file():
                return str(p)
    exe = sys.executable or "python.exe"
    return exe.replace("pythonw.exe", "python.exe")


def log(msg):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            from datetime import datetime
            f.write("%s | %s\n" % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), msg))
    except Exception:
        pass


def main():
    log("start, base=%s" % BASE)

    if not SCRIPT.exists():
        log("abort: build_dashboard.py missing")
        return 1

    py = find_python()
    log("python=%s" % py)

    try:
        r = subprocess.run([py, str(SCRIPT)], cwd=str(BASE),
                           capture_output=True, timeout=180)
        log("exit=%d stdout=%s stderr=%s" % (
            r.returncode,
            r.stdout.decode("utf-8", "ignore").strip(),
            r.stderr.decode("utf-8", "ignore").strip()))
    except Exception as e:
        log("run error: %r" % (e,))

    if not HTML.exists():
        log("abort: html missing")
        return 1

    log("html mtime=%s" % HTML.stat().st_mtime)
    try:
        webbrowser.open(HTML.as_uri())
        log("opened %s" % HTML.as_uri())
    except Exception as e:
        log("open error: %r" % (e,))

    return 0


if __name__ == "__main__":
    sys.exit(main())
