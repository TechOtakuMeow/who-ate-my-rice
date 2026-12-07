# -*- coding: utf-8 -*-
# 白饭账本 · who-ate-my-rice
# Copyright (C) 2026 TechOtakuMeow
# SPDX-License-Identifier: GPL-3.0-or-later

"""把仓库里的 skill/ 目录装配成一个可分发的技能 zip。

    python tools/build_skill_package.py --version 1.2.0 --out dist
    python tools/build_skill_package.py --install        # 同时装到 ~/.workbuddy/skills/

产出的 zip 顶层目录是 who-ate-my-rice/，里面：
    SKILL.md
    LICENSE
    references/verdicts.md
    references/update-prices.md      ← 由 docs/update-prices-with-agent.md 复制
    scripts/{build_dashboard.py, api_cost.py, update_prices.py, pricing.toml}

技能代码与仓库同一份源码，不在这里另存副本——打包时现拷，所以不会走样。
"""
import argparse
import os
import re
import shutil
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SKILL_SRC = os.path.join(ROOT, "skill")
NAME = "who-ate-my-rice"

SCRIPTS = ["build_dashboard.py", "api_cost.py", "update_prices.py", "pricing.toml"]
EXTRA_DOC = (os.path.join(ROOT, "docs", "update-prices-with-agent.md"),
             os.path.join("references", "update-prices.md"))


def version_from_skill():
    with open(os.path.join(SKILL_SRC, "SKILL.md"), encoding="utf-8") as f:
        m = re.search(r"^version:\s*(\S+)\s*$", f.read(), re.M)
    return m.group(1) if m else "0.0.0"


def assemble(stage, version):
    """把技能目录拼出来。target = stage/who-ate-my-rice"""
    target = os.path.join(stage, NAME)
    if os.path.isdir(target):
        shutil.rmtree(target)
    os.makedirs(os.path.join(target, "scripts"))

    shutil.copy2(os.path.join(SKILL_SRC, "SKILL.md"), os.path.join(target, "SKILL.md"))
    # 跨 agent 安装器：装到 ~/.workbuddy / ~/.qclaw / ~/.claude 等技能目录
    shutil.copy2(os.path.join(SKILL_SRC, "install.py"), os.path.join(target, "install.py"))
    # 技能市场按扩展名白名单收文件，无后缀的 LICENSE 会被 400 拒掉，改名成 .txt
    shutil.copy2(os.path.join(ROOT, "LICENSE"), os.path.join(target, "LICENSE.txt"))

    # 图标不进技能包：市场只收白名单后缀（png 会被 400 拒），
    # 列表图标只能在 SkillHub 网页后台设，图原图在 assets/icon-512.png

    refs = os.path.join(SKILL_SRC, "references")
    os.makedirs(os.path.join(target, "references"), exist_ok=True)
    for f in sorted(os.listdir(refs)):
        if f.endswith(".md"):
            shutil.copy2(os.path.join(refs, f), os.path.join(target, "references", f))

    src_doc, rel_doc = EXTRA_DOC
    if os.path.isfile(src_doc):
        shutil.copy2(src_doc, os.path.join(target, rel_doc))
    else:
        raise SystemExit("缺少文件: %s" % src_doc)

    for s in SCRIPTS:
        p = os.path.join(ROOT, s)
        if not os.path.isfile(p):
            raise SystemExit("缺少文件: %s" % p)
        shutil.copy2(p, os.path.join(target, "scripts", s))

    # 校验版本号与目录一致，避免打了旧标签发新包
    md = open(os.path.join(target, "SKILL.md"), encoding="utf-8").read()
    if version and ("version: %s" % version) not in md:
        print("提示：SKILL.md 里的 version 与 --version %s 不一致" % version)
    return target


def make_zip(target, out_dir, version):
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, "%s-skill-%s.zip" % (NAME, version))
    count = 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for root, _dirs, files in os.walk(target):
            for f in files:
                full = os.path.join(root, f)
                z.write(full, os.path.relpath(full, os.path.dirname(target)))
                count += 1
    return out, count


def install(target):
    """装到本机技能目录。目录名必须是技能名本身，WorkBuddy 只认这一层。"""
    home = os.path.expanduser("~")
    dst = os.path.join(home, ".workbuddy", "skills", NAME)
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(target, dst)
    return dst


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", default="", help="默认取 skill/SKILL.md 里的 version")
    ap.add_argument("--out", default=os.path.join(ROOT, "dist"))
    ap.add_argument("--install", action="store_true", help="同时装到 ~/.workbuddy/skills/")
    args = ap.parse_args()

    version = args.version.lstrip("v") or version_from_skill()
    stage = os.path.join(args.out, "skill")
    target = assemble(stage, version)
    out, n = make_zip(target, args.out, version)
    print("技能包：%s（%d 个文件，%.1f KB）" % (out, n, os.path.getsize(out) / 1024))

    if args.install:
        print("已安装到：%s" % install(target))
    return 0


if __name__ == "__main__":
    sys.exit(main())
