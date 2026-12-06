# -*- coding: utf-8 -*-
# 白饭账本 · who-ate-my-rice
# Copyright (C) 2026 TechOtakuMeow
# SPDX-License-Identifier: GPL-3.0-or-later

"""把发行包提交给 VirusTotal，并把扫描链接写进 Release 说明。

杀软 0 检测证明不了没有后门，但它能排除「已知恶意软件」，而且用户点开链接
就能自己看，不需要相信任何人的口头保证。

用法：

    VT_API_KEY=... python vt_scan.py --dir release --tag v1.2.0
    python vt_scan.py --dir release --tag v1.2.0 --repo owner/name
    python vt_scan.py --dir release --tag v1.2.0 --dry-run    # 只看生成的表格

写入 Release 需要令牌：GITHUB_TOKEN，或本地 ~/.workbuddy/gh_token。
免费 API 限速 4 次/分钟、500 次/天，所以每次请求之间要 sleep。
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

VT_BASE = "https://www.virustotal.com/api/v3"
GH_BASE = "https://api.github.com"
MARK_START = "<!-- vt-scan:start -->"
MARK_END = "<!-- vt-scan:end -->"
PAUSE = 16  # 秒，免费额度 4 次/分钟


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def vt_get(key, path):
    req = urllib.request.Request(VT_BASE + path, headers={"x-apikey": key})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def vt_upload(key, path):
    boundary = uuid.uuid4().hex
    name = os.path.basename(path)
    head = ('--%s\r\nContent-Disposition: form-data; name="file"; filename="%s"\r\n'
            'Content-Type: application/octet-stream\r\n\r\n' % (boundary, name)).encode("utf-8")
    tail = ("\r\n--%s--\r\n" % boundary).encode("utf-8")
    with open(path, "rb") as f:
        body = head + f.read() + tail
    req = urllib.request.Request(
        VT_BASE + "/files", data=body,
        headers={"x-apikey": key,
                 "Content-Type": "multipart/form-data; boundary=%s" % boundary})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(r.read())


def scan(key, path):
    """返回 (sha256, 状态文字)。已在库里的直接读统计，否则上传后排队等结果。"""
    digest = sha256_of(path)
    try:
        data = vt_get(key, "/files/" + digest)
        stats = data["data"]["attributes"].get("last_analysis_stats") or {}
        bad = int(stats.get("malicious", 0)) + int(stats.get("suspicious", 0))
        total = sum(int(v) for v in stats.values() if isinstance(v, int))
        if bad:
            return digest, "**%d / %d 报毒**" % (bad, total)
        return digest, "0 / %d 报毒" % total if total else "已收录"
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise

    vt_upload(key, path)
    time.sleep(PAUSE)
    try:
        data = vt_get(key, "/files/" + digest)
        stats = data["data"]["attributes"].get("last_analysis_stats") or {}
        bad = int(stats.get("malicious", 0)) + int(stats.get("suspicious", 0))
        total = sum(int(v) for v in stats.values() if isinstance(v, int))
        if total and not bad:
            return digest, "0 / %d 报毒" % total
        if bad:
            return digest, "**%d / %d 报毒**" % (bad, total)
    except urllib.error.HTTPError:
        pass
    return digest, "刚提交，结果几分钟后出"


SKILLHUB_HOST = "https://api.skillhub.cn"
SKILLHUB_SLUG = "who-ate-my-rice"
SKILLHUB_WEB = "https://skillhub.cn"


def fetch_skillhub_reports(slug, version, timeout=15):
    """取 SkillHub 的安全审核结论（每个引擎一条）。取不到就返回空表，不阻断发布。"""
    url = "%s/api/v1/skills/%s" % (SKILLHUB_HOST, slug)
    req = urllib.request.Request(url, headers={"Accept": "application/json",
                                               "X-SkillHub-Caller": "cli"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            d = json.loads(r.read().decode("utf-8") or "{}")
    except Exception as e:                                    # noqa: BLE001
        print("SkillHub 报告取不到（不影响发布）：%s" % e)
        return []
    got = (d.get("latestVersion") or {}).get("version") or ""
    if version and got and got.lstrip("v") != version.lstrip("v"):
        print("SkillHub 最新版本是 %s，不是 %s，跳过报告" % (got, version))
        return []
    out = []
    for name, rep in (d.get("securityReports") or {}).items():
        rep = rep or {}
        status = rep.get("status") or "unknown"
        text = rep.get("statusText") or status
        link = rep.get("reportUrl") or ""
        out.append((name, status, text, link))
    return sorted(out)


def build_block(rows, skill_rows=None, skill_zip=None):
    """VT 表格 + 技能包那一行（SkillHub 的安全审核结论）。

    技能包不在 VirusTotal 里单列，它和平台包同一份源码；把 SkillHub 两个引擎的
    结论放同一张表，用户在一处就能看完所有扫描。
    """
    lines = [MARK_START,
             "",
             "## VirusTotal",
             "",
             "| 文件 | 结果 | 报告 |",
             "|---|---|---|"]
    for name, digest, verdict in rows:
        lines.append("| `%s` | %s | [查看](https://www.virustotal.com/gui/file/%s) |"
                     % (name, verdict, digest))
    if skill_rows:
        verd = " · ".join("%s %s" % (n, t) for n, _s, t, _l in skill_rows)
        # sanbu 的报告是带签名的临时地址（q-signature），写进仓库会被 GitHub 的
        # push protection 当成泄露密钥拦下；这类链接一律换成 SkillHub 页面。
        page = "%s/skills/%s" % (SKILLHUB_WEB, SKILLHUB_SLUG)
        parts = []
        for n, _s, _t, l in skill_rows:
            if not l:
                parts.append(n)
            elif "q-signature=" in l:
                parts.append(n)          # 见上面注释：不直链，末尾统一给 SkillHub 页面
            else:
                parts.append("[%s](%s)" % (n, l))
        links = " · ".join(parts) + " · [SkillHub](%s)" % page
        lines.append("| `%s`（SkillHub 安全审核） | %s | %s |"
                     % (skill_zip or "技能包", verd, links))
    lines.append(MARK_END)
    return "\n".join(lines)


def update_release_body(token, repo, tag, block):
    """把扫描结果写进 Release 说明，替换掉上一次的块。

    注意：GitHub 没有「按 tag 更新」的接口——PATCH /releases/tags/{tag} 会 404。
    必须先用 tag 查到 release id，再按 id 更新（2026-12-05 踩过）。
    """
    def call(url, method="GET", data=None):
        req = urllib.request.Request(
            url, method=method,
            data=json.dumps(data).encode() if data else None,
            headers={"Authorization": "Bearer " + token,
                     "Accept": "application/vnd.github+json",
                     "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())

    rel = call("%s/repos/%s/releases/tags/%s"
               % (GH_BASE, repo, urllib.parse.quote(tag)))
    body = rel.get("body") or ""
    if MARK_START in body and MARK_END in body:
        head, rest = body.split(MARK_START, 1)
        body = head + block + rest.split(MARK_END, 1)[1]
    else:
        body = body.rstrip() + "\n\n" + block + "\n"
    call("%s/repos/%s/releases/%d" % (GH_BASE, repo, rel["id"]), "PATCH", {"body": body})
    return rel.get("html_url")


def guess_repo():
    """从当前目录的 git remote 推 owner/name。"""
    try:
        out = subprocess.run(["git", "remote", "get-url", "origin"],
                             capture_output=True, text=True).stdout.strip()
    except Exception:
        return ""
    m = re.search(r"github\.com[:/]([^/]+/[^/\s]+?)(?:\.git)?$", out)
    return m.group(1) if m else ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="release")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--repo", help="owner/name，默认取 GITHUB_REPOSITORY 或 git remote")
    args = ap.parse_args()

    files = sorted(os.path.join(args.dir, f) for f in os.listdir(args.dir)
                   if f.endswith((".zip", ".tar.gz")))
    if not files:
        print("没有待扫描的包")
        return 0

    key = os.environ.get("VT_API_KEY", "").strip()
    if not key or args.dry_run:
        rows = [(os.path.basename(f), sha256_of(f), "（dry-run 未提交）") for f in files]
        print(build_block(rows, fetch_skillhub_reports(SKILLHUB_SLUG, args.tag),
                          "who-ate-my-rice-skill-%s.zip" % args.tag.lstrip("v")))
        return 0

    rows = []
    for i, f in enumerate(files):
        if i:
            time.sleep(PAUSE)
        digest, verdict = scan(key, f)
        print("%-45s %s" % (os.path.basename(f), verdict))
        rows.append((os.path.basename(f), digest, verdict))

    # 刚上传的包要过一会儿才有结果，等一轮再补一次，页面上就不用全是「刚提交」
    if any("刚提交" in v for _n, _d, v in rows):
        print("等 60 秒让 VirusTotal 出结果…")
        time.sleep(60)
        fixed = []
        for name, digest, verdict in rows:
            if "刚提交" in verdict:
                time.sleep(PAUSE)
                try:
                    data = vt_get(key, "/files/" + digest)
                    stats = data["data"]["attributes"].get("last_analysis_stats") or {}
                    bad = int(stats.get("malicious", 0)) + int(stats.get("suspicious", 0))
                    total = sum(int(v) for v in stats.values() if isinstance(v, int))
                    if total:
                        verdict = ("**%d / %d 报毒**" % (bad, total)) if bad else ("0 / %d 报毒" % total)
                except Exception:
                    pass
            fixed.append((name, digest, verdict))
        rows = fixed

    skill_rows = fetch_skillhub_reports(SKILLHUB_SLUG, args.tag)
    skill_zip = "who-ate-my-rice-skill-%s.zip" % args.tag.lstrip("v")
    block = build_block(rows, skill_rows, skill_zip)
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if not token:                     # 本地手动跑时用个人令牌，CI 里走 GITHUB_TOKEN
        try:
            with open(os.path.expanduser("~/.workbuddy/gh_token"), encoding="utf-8") as f:
                token = f.read().strip()
        except OSError:
            token = ""
    repo = (args.repo or os.environ.get("GITHUB_REPOSITORY", "")).strip() or guess_repo()
    if token and repo:
        print("已写入 Release：", update_release_body(token, repo, args.tag, block))
    else:
        print(block)
    return 0


if __name__ == "__main__":
    sys.exit(main())
