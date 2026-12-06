# -*- coding: utf-8 -*-
# 白饭账本 · who-ate-my-rice
# Copyright (C) 2026 TechOtakuMeow
# SPDX-License-Identifier: GPL-3.0-or-later

"""查 SkillHub 上某个技能的安全审核状态，用来做「先过审、再发 GitHub」的闸门。

    python tools/skillhub_status.py                     # 查本项目的技能
    python tools/skillhub_status.py --slug 别的技能
    python tools/skillhub_status.py --expect 1.2.0      # 版本不符就非 0 退出

退出码：0 已过审且版本对得上；1 没过审 / 版本没上去 / 查不到。
令牌从 ~/.skillhub/credentials.json 读（skillhub login 写进去的），
没有令牌时退化成只查公开接口——那时看不到未过审的版本。
"""
import argparse
import io
import json
import os
import sys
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--slug", default=DEFAULT_SLUG)
    ap.add_argument("--expect", help="期望的版本号（不带 v），对不上就报错")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    token = load_token()

    # 没有令牌（比如 CI 里）就看公开版本列表：能公开列出＝已过审。
    # 未过审的版本只在带令牌的接口里可见。
    if not token:
        try:
            pub = fetch("/api/v1/skills/%s/versions" % args.slug)
        except Exception as e:                                # noqa: BLE001
            print("查询失败：%s" % e)
            return 1
        have = [v.get("version") for v in (pub.get("versions") or [])]
        want = (args.expect or "").lstrip("v")
        hit = (want in have) if want else bool(have)
        print("技能：%s  公开版本：%s" % (args.slug, "、".join(have) or "（没有）"))
        if want and not hit:
            print("  ! 公开列表里没有 %s —— 先在 SkillHub 上传并等过审" % want)
        print("结论：%s" % ("可以发 GitHub" if hit else "先别发 GitHub"))
        if args.json:
            print(json.dumps({"slug": args.slug, "public": have, "ok": hit}, ensure_ascii=False))
        return 0 if hit else 1

    try:
        d = fetch("/api/v1/skills/" + args.slug, token)
    except Exception as e:                                    # noqa: BLE001
        print("查询失败：%s" % e)
        return 1

    ver = (d.get("latestVersion") or {}).get("version") or ""
    reports = d.get("securityReports") or {}
    ok = bool(ver)
    lines = ["技能：%s  最新版本：%s" % (args.slug, ver or "（还没上架）")]

    for name, r in reports.items():
        status = (r or {}).get("status") or "unknown"
        text = (r or {}).get("statusText") or ""
        flag = "✓" if status == "benign" else "!"
        if status != "benign":
            ok = False
        lines.append("  %s %-6s %s %s" % (flag, name, status, text))
    if not reports:
        lines.append("  （没有安全报告：可能还没扫，或版本未过审）")
        ok = False

    if args.expect:
        want = args.expect.lstrip("v")
        if ver != want:
            lines.append("  ! 期望 %s，实际 %s —— 先把这个版本传上去并过审" % (want, ver or "无"))
            ok = False

    print("\n".join(lines))
    if args.json:
        print(json.dumps({"slug": args.slug, "version": ver,
                          "reports": {k: (v or {}).get("status") for k, v in reports.items()},
                          "ok": ok}, ensure_ascii=False))
    if ok:
        print("结论：可以发 GitHub")
    else:
        print("结论：先别发 GitHub")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
