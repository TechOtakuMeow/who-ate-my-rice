# -*- coding: utf-8 -*-
# 白饭账本 · who-ate-my-rice
# Copyright (C) 2026 TechOtakuMeow
# SPDX-License-Identifier: GPL-3.0-or-later

"""造一份假的 DSH 会话缓存，用于冒烟测试「只装 DSH、没装 WorkBuddy」的场景。

    python tools/make_fake_dsh.py /tmp/dsh

只写 tokenUsage / modelSelection / title 这几个 build_dashboard 会读的字段，
不含任何真实对话内容。
"""
import json
import os
import sys

RECORD = {
    "record": {
        "identity": {"createdAt": 1796379116083, "cwd": "/tmp", "formatVersion": 4},
        "rows": {
            "tokenUsage": {"val": {"totals": {
                "cacheReadTokens": 1200,
                "uncachedInputTokens": 340,
                "outputTokens": 56,
                "cacheWriteTokens": 0,
            }}},
            "modelSelection": {"val": {"lastUsed": {
                "provider": "deepseek-account",
                "model": "deepseek-flash",
            }}},
            "title": {"val": "smoke-test"},
        },
    }
}


def main():
    if len(sys.argv) < 2:
        print("用法: python tools/make_fake_dsh.py <dsh根目录>")
        return 2
    root = sys.argv[1]
    sessions = os.path.join(root, "storages", "session_projcache", "sessions")
    os.makedirs(sessions, exist_ok=True)
    path = os.path.join(sessions, "session-smoke0000-0000-0000-0000-000000000000.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(RECORD, f, ensure_ascii=False)
    print("已生成假会话: " + path)
    print("把它作为 WBTD_DSH_ROOT 指过去即可: " + sessions)
    return 0


if __name__ == "__main__":
    sys.exit(main())
