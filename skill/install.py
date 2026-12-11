# -*- coding: utf-8 -*-
# Copyright (C) 2026 TechOtakuMeow
# SPDX-License-Identifier: GPL-3.0-or-later

"""把这份技能装进本机已经装了的 AI agent。

技能名、版本、显示名都从同目录 SKILL.md 读，不写死——这份文件在几个项目里
是一模一样的，复制过去不用改。

    这个脚本是给「拿到 zip 的人」用的，只能复制。仓库自己的发版流程用
    tools/build_skill_package.py --install，装的是刚装配出来的那份。

各家 agent 的技能目录不在一块，脚本探测常见的几处，存在就列出来让你选：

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
    python install.py --list           # 只看探测结果
"""
import argparse
import io
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

CANDIDATES = [
    ("~/.workbuddy/skills", "WorkBuddy / CodeBuddy"),
    ("~/.qclaw/skills", "QClaw / OpenClaw"),
    ("~/.claude/skills", "Claude Code"),
    ("./.workbuddy/skills", "当前目录（项目级）"),
    ("./.claude/skills", "当前目录（项目级）"),
]

# 装给别人时不该带走的：本机的运行期产物、自己的配置和池子
SKIP_NAMES = {
    "install.py",
    "__pycache__",
    "token_dashboard.html",
    "_last_run.log",
    "wb_snapshot.json",
    "wb_snapshot.json.bak",
    "speedtest-result.json",
    "speedtest-result.json.bak",
    "node-pool.user.json",
    ".serve-token",
    ".serve-url.txt",
    ".serve.pid",
    "serve.log",
}
SKIP_SUFFIX = (".pyc", ".log", ".tmp", ".pid", ".bat", ".sh")   # 平台入口是给人用的，不装进技能


def _ignore(_dir, names):
    return [n for n in names if n in SKIP_NAMES or n.endswith(SKIP_SUFFIX)]


def read_meta():
    """从 SKILL.md 的 frontmatter 里取 name / version / displayName。"""
    name, version, display = "", "?", ""
    path = os.path.join(HERE, "SKILL.md")
    try:
        with io.open(path, encoding="utf-8") as f:
            head = f.read(4000)
    except OSError:
        return name, version, display
    for line in head.splitlines():
        m = re.match(r"^(name|version|displayName):\s*(.+?)\s*$", line)
        if not m:
            continue
        if m.group(1) == "name":
            name = m.group(2)
        elif m.group(1) == "version":
            version = m.group(2)
        else:
            display = m.group(2)
    return name, version, display


NAME, VERSION, DISPLAY = read_meta()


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
    shutil.copytree(HERE, dst, ignore=_ignore)


def main():
    ap = argparse.ArgumentParser(description="把 %s 技能装进本机的 agent" % (DISPLAY or NAME or "这份"))
    ap.add_argument("--yes", action="store_true", help="全部装上，不逐个确认")
    ap.add_argument("--force", action="store_true", help="已装过也覆盖")
    ap.add_argument("--dest", help="技能根目录（会把技能装进去）")
    ap.add_argument("--list", action="store_true", help="只列出探测结果")
    args = ap.parse_args()

    if not NAME:
        print("同目录 SKILL.md 里没有 name 字段，认不出这是什么技能，停下。")
        return 1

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
        print("这不影响使用：直接跑同目录 scripts/ 里的脚本，效果一样。")
        print("差距只是不能让 agent 替你读结论，得自己看结果。")
        print()
        print("如果确实装了别的 agent，用 --dest 指定它的技能根目录：")
        print('    python install.py --dest "~/.某agent/skills"')
        return 1

    print("技能：%s   版本：%s" % (DISPLAY or NAME, VERSION))
    print("探测到的技能目录：")
    for p, who in roots:
        dst = os.path.join(p, NAME)
        state = "  已装 %s" % read_version(dst) if os.path.isdir(dst) else ""
        print("  %-28s %-22s%s" % (p, who, state))
    if args.list:
        return 0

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
        print("新开一个会话（或重启 agent）之后生效。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
