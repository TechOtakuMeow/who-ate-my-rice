# -*- coding: utf-8 -*-
# 白饭账本 · who-ate-my-rice
# Copyright (C) 2026 TechOtakuMeow
# SPDX-License-Identifier: GPL-3.0-or-later

"""打包产物（Linux / macOS）的入口：生成面板并尝试在浏览器中打开。

源码运行时不需要本文件——直接用 build_dashboard.py 或 launch.bat 即可。
这里刻意不复用 launcher.py 的 find_python 逻辑：解释器已经打进包里，
再去找系统 Python 只会引入无谓的失败分支。
"""
import sys
import webbrowser
from pathlib import Path

import build_dashboard


def main():
    rc = build_dashboard.main()

    html = Path(build_dashboard.OUT)
    if not html.is_file():
        # main() 已经打印过原因（多半是没找到会话日志），不再重复
        return rc if isinstance(rc, int) else 1

    uri = html.resolve().as_uri()
    print()
    print("面板已生成：" + str(html))

    opened = False
    try:
        opened = webbrowser.open(uri)
    except Exception as e:                                  # noqa: BLE001
        print("调用浏览器失败：%r" % (e,))

    if opened:
        print("已在浏览器中打开。")
    else:
        print("没能自动打开浏览器，请手动访问：")
        print("  " + uri)
        print("如果这是无桌面的服务器，把 token_dashboard.html 拷到有浏览器的机器上打开即可。")

    return rc if isinstance(rc, int) else 0


if __name__ == "__main__":
    sys.exit(main())
