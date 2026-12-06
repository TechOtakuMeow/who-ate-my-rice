# -*- coding: utf-8 -*-
# 白饭账本 · who-ate-my-rice
# Copyright (C) 2026 TechOtakuMeow
# SPDX-License-Identifier: GPL-3.0-or-later

"""按 GitHub 官方语法检查 md 里的表格与折叠块。

    python check_md.py README.md docs/releases/v1.1.0.md

只查最容易出错、肉眼又看不出的几项：
  1. 表格前是否空行
  2. 分隔行是否紧跟表头（中间不能有空行）
  3. 每列分隔符是否至少 3 个连字符
  4. <details> 里 summary 后是否空行
"""
import io
import re
import sys

SEP = re.compile(r'^\s*\|?[\s:|-]+\|?\s*$')
DASHES = re.compile(r'^:?-{1,}:?$')


def check(path):
    lines = io.open(path, encoding="utf-8").read().splitlines()
    bad = []
    fence = None                      # 代码块里的是示例，不是真表格，跳过
    for i, ln in enumerate(lines):
        stripped = ln.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            mark = stripped[:3]
            fence = None if fence == mark else (fence or mark)
            continue
        if fence:
            continue
        if not SEP.match(ln) or "-" not in ln or "|" not in ln:
            continue
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if not all(DASHES.match(c) for c in cells if c):
            continue
        # 这是表格分隔行
        if i == 0 or not lines[i - 1].strip().startswith("|"):
            bad.append((i + 1, "分隔行没有紧跟表头（中间有空行，表格会失效）"))
        short = [c for c in cells if c and len(c.strip(":")) < 3]
        if short:
            bad.append((i + 1, "有列的分隔符少于 3 个连字符：%s" % short))
        # 表头紧贴分隔行时才谈「表格前空行」；否则上面那条已经报过了
        head = i - 1
        if head > 0 and lines[head].strip().startswith("|") and lines[head - 1].strip():
            bad.append((head + 1, "表格前缺空行"))
    fence = None
    for i, ln in enumerate(lines):
        stripped = ln.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            mark = stripped[:3]
            fence = None if fence == mark else (fence or mark)
            continue
        if fence:
            continue
        if "<summary>" in ln and i + 1 < len(lines) and lines[i + 1].strip():
            bad.append((i + 2, "summary 后缺空行，里面的 Markdown 不会解析"))
    return bad


def main():
    files = sys.argv[1:]
    if not files:
        print("用法: python tools/check_md.py <file.md> [...]")
        return 2
    total = 0
    for f in files:
        problems = check(f)
        if problems:
            total += len(problems)
            print("✗ %s" % f)
            for line, msg in problems:
                print("   行%-4d %s" % (line, msg))
        else:
            print("✓ %s" % f)
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
