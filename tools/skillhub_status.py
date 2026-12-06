# -*- coding: utf-8 -*-
# 白饭账本 · who-ate-my-rice
# Copyright (C) 2026 TechOtakuMeow
# SPDX-License-Identifier: GPL-3.0-or-later

"""查 SkillHub 上某个技能的安全审核状态，用来做「先过审、再发 GitHub」的闸门。

    python tools/skillhub_status.py                         # 查本项目的技能
    python tools/skillhub_status.py --slug 别的技能
    python tools/skillhub_status.py --expect 1.2.0          # 版本不符就非 0 退出
    python tools/skillhub_status.py --expect 1.2.0 --wait   # 每分钟重查，直到过审

SkillHub 的审核通常几分钟就出结果（实测 3–10 分钟），所以 --wait 默认间隔 60 秒、
最多等 15 分钟。别按「半小时」估，会白等。

退出码：0 已过审且版本对得上；1 没过审 / 版本没上去 / 查不到。
令牌从 ~/.skillhub/credentials.json 读（skillhub login 写进去的），
没有令牌时退化成只查公开接口——那时看不到未过审的版本。
"""
import argparse
import io
import json
import os
import sys
import time
import urllib.request

HOST = "https://api.skillhub.cn"
DEFAULT_SLUG = "who-ate-my-rice"


def load_token():
    p = os.path.expanduser("~/.skillhub/credentials.json")
    try:
        d = json.load(io.open(p, encoding="utf-8"))
        return (d.get("user") or {}).get("token") or (d.get("orgs") or {}).get("token") or ""
    except (OSError, ValueError):
        return ""


def fetch(path, token=""):
    req = urllib.request.Request(HOST + path, headers={
        "X-SkillHub-Caller": "cli", "Accept": "application/json",
        **({"Authorization": "Bearer " + token} if token else {}),
    })
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8") or "{}")


def probe(slug, expect, token):
    """返回 (ok, 行列表)。ok 为真表示这个版本已过审、可以发 GitHub。"""
    want = (expect or "").lstrip("v")
    lines = []

    # 没有令牌（比如 CI 里）就看公开版本列表：能公开列出＝已过审。
    # 未过审的版本只在带令牌的接口里可见。
    if not token:
        pub = fetch("/api/v1/skills/%s/versions" % slug)
        have = [v.get("version") for v in (pub.get("versions") or [])]
        ok = (want in have) if want else bool(have)
        lines.append("技能：%s  公开版本：%s" % (slug, "、".join(have) or "（没有）"))
        if want and not ok:
            lines.append("  ! 公开列表里没有 %s —— 先在 SkillHub 上传并等过审" % want)
        return ok, lines

    d = fetch("/api/v1/skills/" + slug, token)
    ver = (d.get("latestVersion") or {}).get("version") or ""
    reports = d.get("securityReports") or {}
    ok = bool(ver)
    lines.append("技能：%s  最新版本：%s" % (slug, ver or "（还没上架）"))
    for name, r in reports.items():
        status = (r or {}).get("status") or "unknown"
        text = (r or {}).get("statusText") or ""
        lines.append("  %s %-6s %s %s" % ("✓" if status == "benign" else "!", name, status, text))
        if status != "benign":
            ok = False
    if not reports:
        lines.append("  （没有安全报告：可能还没扫，或版本未过审）")
        ok = False
    if want and ver != want:
        lines.append("  ! 期望 %s，实际 %s —— 先把这个版本传上去并过审" % (want, ver or "无"))
        ok = False
    return ok, lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--slug", default=DEFAULT_SLUG)
    ap.add_argument("--expect", help="期望的版本号（不带 v），对不上就报错")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--wait", action="store_true", help="没过审就重查，直到过审或超时")
    ap.add_argument("--interval", type=int, default=60, help="重查间隔（秒），默认 60")
    ap.add_argument("--timeout", type=int, default=900, help="最多等多久（秒），默认 900")
    args = ap.parse_args()

    token = load_token()
    started = time.time()
    tries = 0
    ok = False

    while True:
        tries += 1
        try:
            ok, lines = probe(args.slug, args.expect, token)
        except Exception as e:                                # noqa: BLE001
            ok, lines = False, ["查询失败：%s" % e]

        if tries > 1:
            print("—— 第 %d 次（已等 %d 秒）——" % (tries, int(time.time() - started)))
        print("\n".join(lines))
        if args.json:
            print(json.dumps({"slug": args.slug, "ok": ok}, ensure_ascii=False))

        if ok or not args.wait:
            break
        if time.time() - started + args.interval > args.timeout:
            print("等满 %d 秒仍未过审，放弃。" % args.timeout)
            break
        time.sleep(args.interval)

    print("结论：%s" % ("可以发 GitHub" if ok else "先别发 GitHub"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
