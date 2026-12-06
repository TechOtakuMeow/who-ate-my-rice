# -*- coding: utf-8 -*-
# 白饭账本 · who-ate-my-rice
# Copyright (C) 2026 TechOtakuMeow
# SPDX-License-Identifier: GPL-3.0-or-later

"""用 GitHub API 干活，替代「点网页 + 逐字敲」那套。

令牌从环境变量 GH_TOKEN 读；没有就读 ~/.workbuddy/gh_token。

    python tools/gh.py release-view v1.2.0
    python tools/gh.py release-edit v1.2.0 --notes-file docs/releases/v1.2.0.md --title "白饭账本 v1.2.0"
    python tools/gh.py release-delete v1.1.0
    python tools/gh.py ci list
    python tools/gh.py ci status
    python tools/gh.py ci logs --job publish --tail 120
    python tools/gh.py ci cancel <run-id>
    python tools/gh.py ci rerun <run-id> [--failed-only]

这是技能 `github-repo-ops` 里那份脚本的同步副本，改的时候两边一起改。
Actions secrets 的写入需要 libsodium 加密（X25519 sealed box），标准库做不了。
"""

import argparse
import io
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import zipfile

API = "https://api.github.com"
TOKEN_FILE = os.path.expanduser("~/.workbuddy/gh_token")
REPO = None


def token():
    for key in ("GH_TOKEN", "GITHUB_TOKEN"):
        v = os.environ.get(key)
        if v:
            return v.strip()
    try:
        with open(TOKEN_FILE, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        sys.exit("没找到令牌：设置 GH_TOKEN，或写入 %s\n"
                 "创建地址 https://github.com/settings/personal-access-tokens/new\n"
                 "需要 Contents: Read and write；看 CI 再加 Actions: Read and write" % TOKEN_FILE)


def guess_repo():
    """从 git remote 推 owner/name。"""
    try:
        out = subprocess.run(["git", "remote", "get-url", "origin"],
                             capture_output=True, text=True, timeout=10).stdout.strip()
    except Exception:
        return None
    m = re.search(r'github\.com[:/]([^/]+)/([^/.]+)', out)
    return "%s/%s" % (m.group(1), m.group(2)) if m else None


def call(path, method="GET", data=None):
    url = path if path.startswith("http") else API + "/repos/%s%s" % (REPO, path)
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(url, method=method, data=body, headers={
        "Authorization": "Bearer " + token(),
        "Accept": "application/vnd.github+json",
        "Content-Type": "application/json",
        "User-Agent": "gh-api-tool",
    })
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            blob = r.read()
            return json.loads(blob) if blob else None
    except urllib.error.HTTPError as e:
        detail = e.read()[:300].decode("utf-8", "replace")
        hint = ""
        if e.code == 404 and method == "PATCH":
            hint = "\n（404 常见于「按 tag 改」的写法：GitHub 没有 PATCH /releases/tags/{tag}，要先 GET 拿 id）"
        elif e.code == 403:
            hint = "\n（403 多半是令牌权限不够，检查 Contents / Actions 是否为 Read and write）"
        sys.exit("HTTP %d  %s\n%s%s" % (e.code, url, detail, hint))


def release_view(tag):
    rel = call("/releases/tags/" + urllib.parse.quote(tag))
    print("标题: %s" % rel.get("name"))
    print("标签: %s   状态: %s   资产: %d 个"
          % (rel.get("tag_name"), "草稿" if rel.get("draft") else "已发布",
             len(rel.get("assets") or [])))
    print("链接: %s" % rel.get("html_url"))
    print("-" * 60)
    print(rel.get("body") or "(空)")


def release_edit(tag, title=None, notes_file=None):
    rel = call("/releases/tags/" + urllib.parse.quote(tag))
    payload = {}
    if title:
        payload["name"] = title
    if notes_file:
        with open(notes_file, encoding="utf-8") as f:
            payload["body"] = f.read()
    if not payload:
        sys.exit("没给 --title 也没给 --notes-file，无事可做")
    call("/releases/%d" % rel["id"], "PATCH", payload)
    print("已更新 %s：%s" % (tag, "、".join(payload)))


def _runs(limit=10):
    return call("/actions/runs?per_page=%d" % limit)["workflow_runs"]


def _pick(run_id):
    if run_id in (None, "latest"):
        runs = _runs(1)
        if not runs:
            sys.exit("没有运行记录")
        return runs[0]
    return call("/actions/runs/%s" % run_id)


def ci_list(limit=10):
    for r in _runs(limit):
        print("%-12s %-10s %-9s %-20s %s"
              % (r["id"], r["head_branch"] or r["head_sha"][:7],
                 r["status"] + ("/" + r["conclusion"] if r["conclusion"] else ""),
                 (r["created_at"] or "")[:19].replace("T", " "),
                 (r["display_title"] or "")[:40]))


def ci_status(run_id=None):
    run = _pick(run_id)
    print("run %s  %s/%s  %s" % (run["id"], run["status"],
                                 run.get("conclusion") or "-", run.get("html_url")))
    for job in call("/actions/runs/%s/jobs" % run["id"])["jobs"]:
        mark = {"success": "✓", "failure": "✗", "cancelled": "–"}.get(job.get("conclusion"), "·")
        print("  %s %-22s %-10s %s"
              % (mark, job["name"], job.get("conclusion") or job["status"],
                 (job.get("started_at") or "")[:19].replace("T", " ")))
        for step in job.get("steps") or []:
            if step.get("conclusion") in ("failure", "cancelled"):
                print("      ✗ 步骤失败：%s" % step["name"])


def _download_logs(run_id):
    """日志是重定向到签名 URL 的 zip：先拿 Location 再匿名下载，避免把令牌带给 CDN。"""
    url = "%s/repos/%s/actions/runs/%s/logs" % (API, REPO, run_id)

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **kw):
            return None

    opener = urllib.request.build_opener(NoRedirect)
    req = urllib.request.Request(url, headers={
        "Authorization": "Bearer " + token(), "User-Agent": "gh-api-tool"})
    try:
        with opener.open(req, timeout=60) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        if e.code not in (301, 302, 303, 307, 308):
            sys.exit("取日志失败 HTTP %d" % e.code)
        location = e.headers["Location"]
    with urllib.request.urlopen(location, timeout=120) as r:
        return r.read()


def ci_logs(run_id=None, job=None, tail=80):
    run = _pick(run_id)
    zf = zipfile.ZipFile(io.BytesIO(_download_logs(run["id"])))
    names = sorted(zf.namelist())
    if job:
        picked = [n for n in names if job.lower() in n.lower()]
        if not picked:
            sys.exit("没有匹配 %r 的日志，可选：\n  %s"
                     % (job, "\n  ".join(names[:20])))
        names = picked
    for name in names:
        text = zf.read(name).decode("utf-8", "replace")
        print("=" * 70)
        print(name)
        print("=" * 70)
        for line in text.splitlines()[-tail:]:
            print(line)


def release_delete(tag, assume_yes=False):
    """删掉一个 Release，保留 tag。

    GitHub 没有「只关闭下载」的开关：把已发布的 Release 改成 draft 会被**静默忽略**
    （PATCH 返回 200，draft 仍是 false）。要停掉下载只能删掉整个 Release。
    删 Release 不影响 tag——GitHub 仍会为 tag 生成源码归档。
    """
    rel = call("/releases/tags/%s" % tag)
    rid = rel.get("id")
    assets = len(rel.get("assets") or [])
    if not assume_yes:
        ans = input("确认删除 Release %s（id=%s，%d 个资产）？tag 会保留 [y/N] "
                    % (tag, rid, assets)).strip().lower()
        if ans != "y":
            print("已取消")
            return
    call("/releases/%s" % rid, "DELETE")
    print("已删除 Release %s：%d 个资产一并消失；tag %s 仍在，源码归档可下载"
          % (tag, assets, tag))


def main():
    global REPO
    ap = argparse.ArgumentParser(description="GitHub 操作（不需要 gh CLI）")
    ap.add_argument("--repo", help="owner/name，默认取当前目录的 git remote")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("release-view")
    p.add_argument("tag")

    p = sub.add_parser("release-edit")
    p.add_argument("tag")
    p.add_argument("--title")
    p.add_argument("--notes-file")

    p = sub.add_parser("release-delete")
    p.add_argument("tag")
    p.add_argument("--yes", action="store_true", help="不询问，直接删")

    p = sub.add_parser("ci")
    p.add_argument("action", choices=["list", "status", "logs", "cancel", "rerun"])
    p.add_argument("run_id", nargs="?")
    p.add_argument("--job", help="只看名字含该关键字的 job")
    p.add_argument("--tail", type=int, default=80)
    p.add_argument("--failed-only", action="store_true")
    p.add_argument("--limit", type=int, default=10)

    a = ap.parse_args()
    REPO = a.repo or os.environ.get("GH_REPO") or guess_repo()
    if not REPO:
        sys.exit("认不出仓库：加 --repo owner/name，或在 git 仓库里运行")

    if a.cmd == "release-view":
        release_view(a.tag)
    elif a.cmd == "release-edit":
        release_edit(a.tag, a.title, a.notes_file)
    elif a.cmd == "release-delete":
        release_delete(a.tag, a.yes)
    elif a.action == "list":
        ci_list(a.limit)
    elif a.action == "status":
        ci_status(a.run_id)
    elif a.action == "logs":
        ci_logs(a.run_id, a.job, a.tail)
    elif a.action == "cancel":
        call("/actions/runs/%s/cancel" % a.run_id, "POST", {})
        print("已请求取消 run %s" % a.run_id)
    elif a.action == "rerun":
        path = "/actions/runs/%s/%s" % (a.run_id,
                                        "rerun-failed-jobs" if a.failed_only else "rerun")
        call(path, "POST", {})
        print("已请求重跑 run %s%s" % (a.run_id, "（只跑失败的 job）" if a.failed_only else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
