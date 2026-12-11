# -*- coding: utf-8 -*-
# Copyright (C) 2026 TechOtakuMeow
# SPDX-License-Identifier: GPL-3.0-or-later

"""把发行包提交给 VirusTotal，并把扫描结论写进 Release 说明。

表格标题是「安全检测」：VirusTotal 扫平台包，SkillHub 的两个实验室
（科恩 / 云顶）审技能包，全部列在同一张表里。

**绝不把「刚提交」「分析中」这类话写进发布页**——那是一时的状态，写上去就
永远留在页面上。没出结果的文件会被轮询等待（--vt-wait，默认 900 秒），
等不到就不写这一行，并在日志里点名。

注意：云顶（sanbu）的报告链接是带签名的临时地址，含云厂商 Secret ID。
这个块只能通过 API 写进 Release 正文，不能提交进仓库。

杀软 0 检测证明不了没有后门，但它能排除「已知恶意软件」，而且用户点开链接
就能自己看，不需要相信任何人的口头保证。

在脚本所在目录执行：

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


def verdict_of(key, digest):
    """已收录的文件返回结论文字，没收录或还没扫完返回 None。"""
    try:
        data = vt_get(key, "/files/" + digest)
    except urllib.error.HTTPError:
        return None
    stats = data["data"]["attributes"].get("last_analysis_stats") or {}
    total = sum(int(v) for v in stats.values() if isinstance(v, int))
    if not total:
        return None
    bad = int(stats.get("malicious", 0)) + int(stats.get("suspicious", 0))
    return ("**%d / %d 报毒**" % (bad, total)) if bad else ("0 / %d 报毒" % total)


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
    return digest, None          # 还没出结果。绝不写进发布页，调用方负责等或跳过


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


LAB_NAMES = {"keen": "科恩实验室", "sanbu": "云顶实验室"}


def build_block(rows, skill_rows=None, skill_zip=None):
    """安全检测表：VirusTotal 扫发行包，SkillHub 两个实验室审技能包。

    注意：sanbu 的报告链接是带签名的临时地址，含云厂商 Secret ID。
    **这个块只能通过 API 写进 Release 正文，不能提交进仓库**——写进 git 会被
    GitHub 的 push protection 当成泄露密钥拒推。仓库里的 docs/releases/*.md
    用脱敏版本，两者内容一致只差这一条链接。
    """
    lines = [MARK_START,
             "",
             "## 🛡️ 安全检测",
             "",
             "| 文件 | 结果 | 报告 |",
             "|---|---|---|"]
    for name, digest, verdict in rows:
        lines.append("| `%s` | VirusTotal %s | [查看](https://www.virustotal.com/gui/file/%s) |"
                     % (name, verdict, digest))
    for name, _status, text, link in (skill_rows or []):
        lab = LAB_NAMES.get(name, name)
        lines.append("| `%s` · %s | %s | %s |"
                     % (skill_zip or "技能包", lab, text,
                        "[查看](%s)" % link if link else "—"))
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
    ap.add_argument("--vt-wait", type=int, default=900,
                    help="等 VirusTotal 出结果的最长秒数，默认 900；等不到的文件不写进发布页")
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

    # 还没出结果的文件：轮询直到出结果。**绝不把「刚提交」「分析中」这类话写进
    # 发布页**——那是一时的状态，写上去就永远留在那里了。等不到就不写这一行，
    # 并在日志里点名，之后可以单独补跑。
    pending = [(n, d) for n, d, v in rows if v is None]
    deadline = time.time() + args.vt_wait
    while pending and time.time() < deadline:
        print("等 VirusTotal 出结果（剩 %d 个文件，最多再等 %d 秒）…"
              % (len(pending), int(deadline - time.time())))
        time.sleep(40)
        still = []
        for name, digest in pending:
            time.sleep(PAUSE)
            v = verdict_of(key, digest)
            if v is None:
                still.append((name, digest))
            else:
                rows = [(n, d, v if d == digest else cell) for n, d, cell in rows]
        pending = still

    if pending:
        print("! 这些文件 VirusTotal 还没出结果，本次不写进发布页：%s"
              % "、".join(n for n, _d in pending))
    rows = [r for r in rows if r[2] is not None]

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
