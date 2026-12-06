# -*- coding: utf-8 -*-
# 白饭账本 · who-ate-my-rice
# Copyright (C) 2026 TechOtakuMeow
# SPDX-License-Identifier: GPL-3.0-or-later

"""按 references/house-style.md 检查 md 的结构与风格（不查语法，语法归 check_md.py）。

    python check_style.py README.md docs/releases/v1.2.2.md
    python check_style.py --strict README.md     # 警告也算失败

查这些：
  1. H1 恰好一个
  2. 顶级标题（##）以 emoji 开头
  3. <details> 的 summary 后有空行、</details> 前有空行、summary 带 emoji
  4. 发布说明（路径含 releases/）含 📥 下载 / 🆕 本次更新 / ⚠️ 已知限制
  5. 相对链接与图片路径存在，图片 alt 不为空
  6. 连续三个以上空行

错误（fail）只有结构和路径问题；标题没 emoji 之类的算警告，除非 --strict。
"""
import io
import os
import re
import sys
import unicodedata

IMG = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)")
LINK = re.compile(r"(?<!!)\[([^\]]+)\]\(([^)\s]+)")
HEAD2 = re.compile(r"^##\s+(.*)$")


def has_emoji(text):
    for ch in text:
        if unicodedata.category(ch) in ("So", "Sk") and ord(ch) > 0x2000:
            return True
    return False


def in_fence(lines):
    """返回每行是否在代码块里。"""
    flags, fence = [], None
    for ln in lines:
        s = ln.strip()
        if s.startswith("```"):
            fence = None if fence else "```"
            flags.append(True)
            continue
        flags.append(bool(fence))
    return flags


def check(path, is_release=None):
    lines = io.open(path, encoding="utf-8").read().splitlines()
    guarded = in_fence(lines)
    errors, warns = [], []

    if is_release is None:
        is_release = "releases" in path.replace("\\", "/")

    # 发布说明按约定不写 H1（Release 页已经有标题了），只要求正文文档恰好一个
    h1 = [i for i, l in enumerate(lines) if l.startswith("# ") and not guarded[i]]
    if not is_release and len(h1) != 1:
        errors.append("H1 应该恰好 1 个，实际 %d 个" % len(h1))

    for i, l in enumerate(lines):
        if guarded[i]:
            continue
        m = HEAD2.match(l)
        if m and not has_emoji(m.group(1)):
            warns.append("第 %d 行 ## 标题没有 emoji：%s" % (i + 1, m.group(1)[:30]))

    for i, l in enumerate(lines):
        if guarded[i]:
            continue
        if l.strip().startswith("<details>"):
            block = "\n".join(lines[i:i + 4])
            if "<summary>" not in block:
                errors.append("第 %d 行 <details> 后面没有紧跟 <summary>" % (i + 1))
                continue
            sm = re.search(r"<summary>(.*?)</summary>", block)
            if sm and not sm.group(1).strip():
                errors.append("第 %d 行 <summary> 是空的" % (i + 1))
            elif sm and not has_emoji(sm.group(1)):
                warns.append("第 %d 行折叠标题没 emoji：%s" % (i + 1, sm.group(1)[:24]))
            # summary 下一行必须空行，否则里面整段当纯文本
            idx = i + [n for n, x in enumerate(lines[i:i + 4]) if "<summary>" in x][0]
            if idx + 1 < len(lines) and lines[idx + 1].strip() != "":
                errors.append("第 %d 行 </summary> 后缺空行" % (idx + 1))
        if l.strip() == "</details>":
            if i > 0 and lines[i - 1].strip() != "":
                errors.append("第 %d 行 </details> 前缺空行" % (i + 1))

    if is_release:
        head = "\n".join(l for l, g in zip(lines, guarded) if not g)
        for need in ("📥 下载", "🆕 本次更新", "⚠️ 已知限制"):
            if need not in head:
                errors.append("发布说明缺小节：## %s" % need)

    base = os.path.dirname(os.path.abspath(path))
    for i, l in enumerate(lines):
        if guarded[i] or l.strip().startswith("|"):
            continue
        for alt, target in IMG.findall(l):
            if not alt.strip():
                warns.append("第 %d 行图片缺 alt 文本" % (i + 1))
            _check_target(base, target, i, errors)
        for _text, target in LINK.findall(l):
            _check_target(base, target, i, errors)

    run = 0
    for i, l in enumerate(lines):
        run = run + 1 if not l.strip() else 0
        if run == 3:
            warns.append("第 %d 行起连续空行" % (i - 1))

    return errors, warns


def _check_target(base, target, i, errors):
    if re.match(r"^[a-z]+:", target) or target.startswith("#") or target.startswith("/"):
        return
    p = os.path.normpath(os.path.join(base, target.split("#")[0]))
    if not os.path.exists(p):
        errors.append("第 %d 行指向的文件不存在：%s" % (i + 1, target))


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    strict = "--strict" in sys.argv
    if not args:
        print(__doc__)
        return 2

    bad = 0
    for path in args:
        errors, warns = check(path)
        print("== %s" % path)
        for e in errors:
            print("  ✗ %s" % e)
        for w in warns:
            print("  · %s" % w)
        if not errors and not warns:
            print("  ✓ 没发现问题")
        if errors or (strict and warns):
            bad += 1
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
