# -*- coding: utf-8 -*-
# 白饭账本 · who-ate-my-rice
# Copyright (C) 2026 TechOtakuMeow
# SPDX-License-Identifier: GPL-3.0-or-later

"""打 Windows 的两个 zip：完整版（内置 Python）和轻量版（用机器上已有的 Python）。

本地用法：
    python tools/build_win_package.py --version v1.0.0 --out releases

CI 里直接调用同一个脚本，保证本地和 Actions 产出的包一模一样。
嵌入式运行时的 zip 会缓存在 .cache/ 下，重复构建不再下载。
"""
import argparse
import io
import os
import shutil
import sys
import urllib.request
import zipfile

import build_skill_package as bsp

# 英文版 Windows 的控制台编码是 cp1252，直接 print 中文会 UnicodeEncodeError。
# GitHub Actions 的 Windows runner 就是这种环境，所以先把输出通道切成 UTF-8。
for _stream in (sys.stdout, sys.stderr):
    try:
        if _stream and _stream.encoding and _stream.encoding.lower().replace("-", "") != "utf8":
            _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

PY_VER = "3.13.14"
PY_URL = "https://www.python.org/ftp/python/%s/python-%s-embed-amd64.zip" % (PY_VER, PY_VER)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

# 运行时源码只有一份，住在 src/。人用包里脚本摊平到包根——双击入口和
# launcher.py 都按「与本文件同目录」找 build_dashboard.py。

# 两个包都需要的文件：(仓库内相对路径, 包内文件名)
COMMON = [
    ("src/build_dashboard.py", "build_dashboard.py"),
    ("src/api_cost.py", "api_cost.py"),
    ("src/launcher.py", "launcher.py"),
    ("src/update_prices.py", "update_prices.py"),
    ("src/pricing.toml", "pricing.toml"),
    ("assets/icon.ico", "icon.ico"),
    ("LICENSE.md", "LICENSE"),
]

# 额外说明文档：(仓库内路径, 包内文件名)。包内用中文名，用户一眼知道是干什么的。
COMMON_DOCS = [
    ("docs/update-prices-with-agent.md", "更新价格表.md"),
]

# 启动脚本与使用说明放在 packaging/win/<变体>/ 下，构建时按 GBK 写进包里。
# 以前是内联在这个文件里的三引号字符串，改一个 echo 都得动 Python 源码，
# 而且 UTF-8 的 bat 里写中文注释会被 cmd 解析错位，容易踩坑。
LAUNCHER_DIR = os.path.join(ROOT, "packaging", "win")


def copy_launcher(dest_dir, variant):
    """把某个变体的启动脚本 + 使用说明写进包里。

    .bat 必须转成 GBK：cmd 按系统 ANSI 码页解析批处理，UTF-8 的中文 echo
    会变成乱码。.txt 用 UTF-8 BOM，记事本双击打开才不会乱码。
    """
    src_dir = os.path.join(LAUNCHER_DIR, variant)
    if not os.path.isdir(src_dir):
        raise SystemExit("缺少启动脚本目录: %s" % src_dir)

    n = 0
    for name in sorted(os.listdir(src_dir)):
        src = os.path.join(src_dir, name)
        if not os.path.isfile(src):
            continue
        if name.lower().endswith(".bat"):
            text = io.open(src, encoding="utf-8").read().replace("\r\n", "\n")
            write(os.path.join(dest_dir, name), text, encoding="gbk")
        else:
            text = io.open(src, encoding="utf-8").read().replace("\r\n", "\n")
            write(os.path.join(dest_dir, name), text, encoding="utf-8-sig")
        n += 1
    if not n:
        raise SystemExit("启动脚本目录是空的: %s" % src_dir)

    # 全平台共用的简短说明：完整 README 只放 GitHub，包里只留这一页 + 链接
    shared = os.path.join(LAUNCHER_DIR, "..", "README.txt")
    shared = os.path.normpath(shared)
    if os.path.isfile(shared):
        text = io.open(shared, encoding="utf-8").read().replace("\r\n", "\n")
        write(os.path.join(dest_dir, "README.txt"), text, encoding="utf-8-sig")


def fetch_runtime(cache_dir):
    """下载嵌入式 Python，已有缓存就直接用。"""
    os.makedirs(cache_dir, exist_ok=True)
    dest = os.path.join(cache_dir, os.path.basename(PY_URL))
    if os.path.isfile(dest) and os.path.getsize(dest) > 5 * 1024 * 1024:
        print("复用缓存的运行时: %s" % dest)
        return dest
    print("下载 %s" % PY_URL)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(PY_URL, timeout=120) as r, open(dest, "wb") as f:
        shutil.copyfileobj(r, f)
    print("完成，%.2f MB" % (os.path.getsize(dest) / 1024 / 1024))
    return dest


def write(path, text, encoding="utf-8"):
    with open(path, "w", encoding=encoding, newline="\r\n") as f:
        f.write(text)


def copy_common(dest_dir, version):
    for rel, as_name in COMMON:
        src = os.path.join(ROOT, *rel.split("/"))
        if not os.path.isfile(src):
            raise SystemExit("缺少文件: %s" % src)
        shutil.copy2(src, os.path.join(dest_dir, as_name))
    # 说明文档转 UTF-8 BOM：记事本双击打开不乱码
    for rel, as_name in COMMON_DOCS:
        src = os.path.join(ROOT, *rel.split("/"))
        if not os.path.isfile(src):
            raise SystemExit("缺少文件: %s" % src)
        text = io.open(src, encoding="utf-8").read().replace("\r\n", "\n")
        write(os.path.join(dest_dir, as_name), text, encoding="utf-8-sig")
    copy_skill(dest_dir, version)


def copy_skill(dest_dir, version):
    """把装配好的技能目录塞进包里。

    skill/ 只有说明书与细则，脚本由 build_skill_package 从 src/ 挑（INCLUDE 清单），
    这里调它一次，拿到的是「能上架的那一份」，和发到 SkillHub 的完全同源。
    """
    stage = os.path.join(dest_dir, ".skillstage")
    try:
        target = bsp.assemble(stage, version)
        shutil.rmtree(os.path.join(dest_dir, "skill"), ignore_errors=True)
        shutil.move(target, os.path.join(dest_dir, "skill"))
    finally:
        shutil.rmtree(stage, ignore_errors=True)


def zip_dir(src_dir, out_path):
    """打包，跳过运行产物和缓存。"""
    skip = {"token_dashboard.html", "_last_run.log"}
    count = 0
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for root, dirs, files in os.walk(src_dir):
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for f in files:
                if f in skip:
                    continue
                full = os.path.join(root, f)
                z.write(full, os.path.relpath(full, os.path.dirname(src_dir)))
                count += 1
    return count


def build_bundled(version, out_dir, cache_dir, build_root):
    """完整版：脚本 + 嵌入式 Python。"""
    name = "who-ate-my-rice-%s-windows-x64-full" % version
    work = os.path.join(build_root, name)
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(os.path.join(work, "python"), exist_ok=True)

    with zipfile.ZipFile(fetch_runtime(cache_dir)) as z:
        z.extractall(os.path.join(work, "python"))

    copy_common(work, version)
    copy_launcher(work, "bundled")

    out = os.path.join(out_dir, name + ".zip")
    n = zip_dir(work, out)
    print("完整版: %s（%d 个文件，%.1f MB）" % (os.path.basename(out), n,
                                              os.path.getsize(out) / 1024 / 1024))
    return out


def build_slim(version, out_dir, build_root):
    """轻量版：只有脚本，用 WorkBuddy / DSH 自带或系统里的 Python。"""
    name = "who-ate-my-rice-%s-windows-x64-lite" % version
    work = os.path.join(build_root, name)
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work, exist_ok=True)

    copy_common(work, version)
    copy_launcher(work, "slim")

    out = os.path.join(out_dir, name + ".zip")
    n = zip_dir(work, out)
    print("轻量版: %s（%d 个文件，%.1f KB）" % (os.path.basename(out), n,
                                            os.path.getsize(out) / 1024))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", required=True, help="例如 v1.0.0")
    ap.add_argument("--out", default=os.path.join(ROOT, "dist"))
    ap.add_argument("--cache", default=os.path.join(ROOT, ".cache"))
    ap.add_argument("--keep-build", action="store_true", help="保留 .cache/build 下的组装目录（排查用）")
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    build_root = os.path.join(args.cache, "build")
    os.makedirs(build_root, exist_ok=True)

    a = build_bundled(args.version, args.out, args.cache, build_root)
    b = build_slim(args.version, args.out, build_root)

    # 组装目录一套就是 40 MB 上下，留着只会越攒越多
    if not args.keep_build:
        shutil.rmtree(build_root, ignore_errors=True)
    print("\n产物：")
    for p in (a, b):
        print("  " + p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
