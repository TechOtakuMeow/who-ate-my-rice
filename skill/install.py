# -*- coding: utf-8 -*-
# 白饭账本 · who-ate-my-rice
# Copyright (C) 2026 TechOtakuMeow
# SPDX-License-Identifier: GPL-3.0-or-later

"""把这份技能装进本机已经装了的 AI agent。

各家 agent 的技能目录不在一个地方，这个脚本探测常见的几处，存在就列出来，
让你选装到哪些：

    ~/.workbuddy/skills      WorkBuddy / CodeBuddy
    ~/.qclaw/skills          QClaw / OpenClaw
    ~/.claude/skills         Claude Code
    ./.workbuddy/skills      当前目录的项目级技能
    ./.claude/skills         当前目录的项目级技能

用法：

    python install.py                  # 列出探测结果，逐个问
    python install.py --yes            # 全部装上，不问
    python install.py --force          # 已装过也覆盖
    python install.py --dest <目录>    # 只装到指定目录（父目录即技能根）

没有技能机制的 agent（比如只用 DSH 的命令行）不用装这个——直接用同目录
scripts/ 里的脚本就行，效果一样。
"""
import argparse
import io
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "who-ate-my-rice"

CANDIDATES = [
    ("~/.workbuddy/skills", "WorkBuddy / CodeBuddy"),
    ("~/.qclaw/skills", "QClaw / OpenClaw"),
    ("~/.claude/skills", "Claude Code"),
    ("~/.codebuddy/skills", "CodeBuddy"),
    ("./.workbuddy/skills", "当前目录（项目级）"),
    ("./.claude/skills", "当前目录（项目级）"),
]

SKIP = {"install.py", "__pycache__"}


def read_version(path):
    try:
        with io.open(os.path.join(path, "SKILL.md"), encoding="utf-8") as f:
            for line in f:
                if line.startswith("version:"):
                    return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return "?"


def copy_skill(dst):
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(HERE, dst, ignore=shutil.ignore_patterns(*SKIP))


def main():
    ap = argparse.ArgumentParser(description="把白饭账本技能装进本机的 agent")
    ap.add_argument("--yes", action="store_true", help="全部装上，不逐个确认")
    ap.add_argument("--force", action="store_true", help="已装过也覆盖")
    ap.add_argument("--dest", help="技能根目录（会把 %s 装进去）" % NAME)
    ap.add_argument("--list", action="store_true", help="只列出探测结果")
    args = ap.parse_args()

    roots = []
    if args.dest:
        roots.append((os.path.expanduser(args.dest), "用户指定"))
    else:
        for raw, who in CANDIDATES:
            p = os.path.expanduser(raw)
            if os.path.isdir(p):
                roots.append((p, who))

    if not roots:
        print("没探测到任何带技能机制的 agent。")
        print()
        print("这不影响使用：直接跑同目录 scripts/build_dashboard.py，")
        print("或者双击包里的「1-双击启动.bat」，出来的面板一样。")
        print("差距只是不能让 agent 替你读结论，得自己看图表。")
        print()
        print("如果确实装了别的 agent，用 --dest 指定它的技能根目录：")
        print("    python install.py --dest \"~/.某agent/skills\"")
        return 1

    print("探测到的技能目录：")
    for p, who in roots:
        dst = os.path.join(p, NAME)
        state = ""
        if os.path.isdir(dst):
            state = "  已装 %s" % read_version(dst)
        print("  %-28s %-22s%s" % (p, who, state))
    if args.list:
        return 0

    mine = read_version(HERE)
    print("\n本技能版本：%s\n" % mine)

    done = 0
    for p, who in roots:
        dst = os.path.join(p, NAME)
        if os.path.isdir(dst) and not args.force:
            print("跳过 %s：已经装了（%s），要覆盖加 --force" % (who, read_version(dst)))
            continue
        if not args.yes:
            try:
                ans = input("装到 %s（%s）？[y/N] " % (dst, who)).strip().lower()
            except (EOFError, KeyboardInterrupt):
                print("\n已取消，什么都没改。")
                return 1
            if ans != "y":
                print("  跳过")
                continue
        copy_skill(dst)
        done += 1
        print("  已装：%s" % dst)

    print("\n装了 %d 处。" % done)
    if done:
        print("新开一个会话（或重启 agent）之后，直接问「这个月用了多少 token」就能用。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
