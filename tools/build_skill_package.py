# -*- coding: utf-8 -*-
# 白饭账本 · who-ate-my-rice
# Copyright (C) 2026 TechOtakuMeow
# SPDX-License-Identifier: GPL-3.0-or-later

"""把 skill/ 与 src/ 里能上架的那部分装配成一个技能 zip，并按需装到本机。

    python tools/build_skill_package.py --version 1.3.2 --out dist
    python tools/build_skill_package.py --version 1.3.2 --out dist --install

GitHub 仓库是完整项目，SkillHub 只收子集。子集由下面的清单定义：

    INCLUDE  能上架的脚本：只读文件、不调系统命令、不开本地端口
    DATA     这些脚本要的数据

launcher.py（找 Python + 开浏览器）和快捷方式那套只进 GitHub 包，不在清单里。
装配完会扫一遍调度命令字面量，命中直接失败——那是 SkillHub 的高危判定点。

装到本机是**复制**：只复制刚装配出来的这份，不建目录联结、不留路径依赖。
所以本机装的永远是「发布过的版本」，开发中没发布的新改动不会悄悄生效。

产出的 zip 顶层目录是 who-ate-my-rice/。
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
SRC_DIR = os.path.join(ROOT, "src")
NAME = "who-ate-my-rice"

# ---- 上架清单：改这里，别改别处 ----
INCLUDE = ["build_dashboard.py", "api_cost.py", "update_prices.py"]
DATA = ["pricing.toml"]

# 运行期产物与本机数据，永远不进包
SKIP = {
    "token_dashboard.html",
    "_last_run.log",
    "wb_snapshot.json",
    "wb_snapshot.json.bak",
    "install.py",          # 由 assemble 单独补，避免被 copytree 重复带进
    "__pycache__",
    ".DS_Store",
}

# 给 agent 看的价目核对任务书：仓库里在 docs/，技能里要落在 references/
EXTRA_DOC = (os.path.join(ROOT, "docs", "update-prices-with-agent.md"),
             os.path.join("references", "update-prices.md"))
LICENSE_SRC = os.path.join(ROOT, "LICENSE.md")


def version_from_skill():
    with open(os.path.join(SKILL_SRC, "SKILL.md"), encoding="utf-8") as f:
        m = re.search(r"^version:\s*(\S+)\s*$", f.read(), re.M)
    return m.group(1) if m else "0.0.0"


def _ignore(_dir, names):
    return [n for n in names if n in SKIP or n.endswith(".pyc")]


def assemble(stage, version):
    """把技能目录拼出来。target = stage/who-ate-my-rice"""
    version = (version or "").lstrip("v")
    target = os.path.join(stage, NAME)
    if os.path.isdir(target):
        shutil.rmtree(target)

    shutil.copytree(SKILL_SRC, target, ignore=_ignore)
    os.makedirs(os.path.join(target, "scripts"), exist_ok=True)

    # 安装器：技能包里要有一份，拿到 zip 的人靠它装进自己的 agent
    install_py = os.path.join(SKILL_SRC, "install.py")
    if not os.path.isfile(install_py):
        raise SystemExit("缺少文件: %s" % install_py)
    shutil.copy2(install_py, os.path.join(target, "install.py"))

    for f in INCLUDE:
        src = os.path.join(SRC_DIR, f)
        if not os.path.isfile(src):
            raise SystemExit("src/ 里缺少上架脚本: %s" % f)
        shutil.copy2(src, os.path.join(target, "scripts", f))
    for f in DATA:
        src = os.path.join(SRC_DIR, f)
        if not os.path.isfile(src):
            raise SystemExit("src/ 里缺少数据文件: %s" % f)
        shutil.copy2(src, os.path.join(target, "scripts", f))

    # 技能市场按扩展名白名单收文件，无后缀的 LICENSE 会被 400 拒掉，改名成 .txt
    shutil.copy2(LICENSE_SRC, os.path.join(target, "LICENSE.txt"))

    src_doc, rel_doc = EXTRA_DOC
    if not os.path.isfile(src_doc):
        raise SystemExit("缺少文件: %s" % src_doc)
    shutil.copy2(src_doc, os.path.join(target, rel_doc))

    for need in ("SKILL.md", "install.py", "scripts/build_dashboard.py"):
        if not os.path.isfile(os.path.join(target, *need.split("/"))):
            raise SystemExit("技能目录缺文件: %s" % need)

    # 审核会逐文件扫：调度命令字面量一个都不能有
    problems = []
    for base, _dirs, files in os.walk(target):
        for f in files:
            text = open(os.path.join(base, f), "rb").read().decode("utf-8", "ignore").lower()
            for w in ("schtasks", "crontab"):
                if w in text:
                    problems.append("%s 含调度命令字面量 %s" % (f, w))
    if problems:
        raise SystemExit("技能包自检未通过：\n  " + "\n  ".join(problems))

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
    """复制式安装：装的就是刚装配出来的这份，发版时执行。"""
    dst = os.path.join(os.path.expanduser("~"), ".workbuddy", "skills", NAME)
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(target, dst)
    return dst


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", default="", help="默认取 skill/SKILL.md 里的 version")
    ap.add_argument("--out", default=os.path.join(ROOT, "dist"))
    ap.add_argument("--install", action="store_true", help="装配完复制安装到 ~/.workbuddy/skills/")
    ap.add_argument("--keep-stage", action="store_true", help="保留 dist/skill 暂存目录（排查用）")
    args = ap.parse_args()

    version = args.version.lstrip("v") or version_from_skill()
    stage = os.path.join(args.out, "skill")
    target = assemble(stage, version)
    out, n = make_zip(target, args.out, version)
    print("技能包：%s（%d 个文件，%.1f KB）" % (out, n, os.path.getsize(out) / 1024))

    if args.install:
        print("已安装到：%s" % install(target))
        print("新开一个会话（或重启客户端）后生效。")

    if not args.keep_stage:
        shutil.rmtree(stage, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
