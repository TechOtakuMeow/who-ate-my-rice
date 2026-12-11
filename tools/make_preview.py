# -*- coding: utf-8 -*-
# 白饭账本 · who-ate-my-rice
# Copyright (C) 2026 TechOtakuMeow
# SPDX-License-Identifier: GPL-3.0-or-later

"""一条命令生成 README 的预览图。

之前是「开浏览器 → 点按钮 → 截图 → 手动裁剪」，慢且会带上鼠标指针残影。
现在用 Edge 无头模式直接出图：不弹窗、没有光标、不用点按钮（靠 ?range=all）。

    python tools/make_preview.py

依赖：Windows 上的 Edge（系统自带）。其他平台会提示并退出。
产物：docs/preview.png
"""
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

EDGE_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]
# 内容宽度 1400 时，概览卡与第一张图刚好排满，再宽两侧就是空白
WIN_W, WIN_H = 1400, 800
CROP_H = 726          # 裁到这个高度：6 张卡 + 按天趋势整图，底部留一点余量


def find_edge():
    for p in EDGE_CANDIDATES:
        if os.path.exists(p):
            return p
    return None


def build_demo_html(tmp):
    """造演示数据并生成面板，返回 HTML 路径。"""
    import make_demo_data
    sys.argv = ["make_demo_data", tmp]
    make_demo_data.main()

    env = dict(os.environ)
    env.update({
        "WBTD_ROOT": os.path.join(tmp, "projects"),
        "WBTD_DSH_ROOT": os.path.join(tmp, "dsh", "storages", "session_projcache", "sessions"),
        "WBTD_OUT": tmp,
        "WBTD_SNAPSHOT": os.path.join(tmp, "snap.json"),
        "WBTD_EXTRA_ROOTS": os.path.join(tmp, "empty"),
    })
    os.makedirs(env["WBTD_EXTRA_ROOTS"], exist_ok=True)
    subprocess.run([sys.executable, os.path.join(ROOT, "src", "build_dashboard.py")],
                   env=env, check=True, stdout=subprocess.DEVNULL)
    return os.path.join(tmp, "token_dashboard.html")


def main():
    edge = find_edge()
    if not edge:
        print("没找到 Edge。这个脚本依赖 Windows 自带的 Edge 做无头截图。")
        return 2

    tmp = tempfile.mkdtemp(prefix="wbtd_preview_")
    try:
        html = build_demo_html(tmp)
        shot = os.path.join(tmp, "shot.png")
        subprocess.run([
            edge, "--headless=new", "--disable-gpu", "--hide-scrollbars",
            "--force-device-scale-factor=1",
            "--window-size=%d,%d" % (WIN_W, WIN_H),
            "--virtual-time-budget=5000",
            "--screenshot=" + shot,
            "file:///" + html.replace("\\", "/") + "?range=all",
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        import png_edit
        w, h, bpp, px = png_edit.read_png(shot)
        bottom = min(h, CROP_H)
        out = bytearray()
        for y in range(bottom):
            out += px[y * w * bpp:(y + 1) * w * bpp]
        dst = os.path.join(ROOT, "docs", "preview.png")
        png_edit.write_png(dst, w, bottom, bpp, bytes(out))
        print("已生成 %s（%dx%d）" % (os.path.relpath(dst, ROOT), w, bottom))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
