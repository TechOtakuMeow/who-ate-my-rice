# -*- coding: utf-8 -*-
# 白饭账本 · who-ate-my-rice
# Copyright (C) 2026 TechOtakuMeow
# SPDX-License-Identifier: GPL-3.0-or-later

"""用 GitHub API 干活，替代「点网页 + 逐字敲」那套。

令牌从环境变量 GH_TOKEN 读；没有就读 ~/.workbuddy/gh_token。
令牌只授了本仓库，权限范围见 README 的说明。

    python tools/gh.py release-view v1.1.0
    python tools/gh.py release-edit v1.1.0 --notes-file notes.md [--title "白饭账本 v1.1.0"]
    python tools/gh.py ci list
    python tools/gh.py ci status            # 最近一次
    python tools/gh.py ci status 12345678   # 指定 run
    python tools/gh.py ci logs              # 最近一次，打印末尾 80 行
    python tools/gh.py ci logs --job publish --tail 120
    python tools/gh.py ci cancel 12345678
    python tools/gh.py ci rerun 12345678 [--failed-only]

Actions secrets 的写入需要 libsodium 加密（X25519 sealed box），
标准库做不了，所以没提供——换密钥时去网页点一下。
"""
import argparse
import io
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
import zipfile

REPO = os.environ.get("GH_REPO", "TechOtakuMeow/who-ate-my-rice")
API = "https://api.github.com"
TOKEN_FILE = os.path.expanduser("~/.workbuddy/gh_token")


def token():
    tok = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if tok:
        return tok.strip()
    try:
        with open(TOKEN_FILE, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        sys.exit("没找到令牌：设置 GH_TOKEN，或写入 %s" % TOKEN_FILE)


def call(path, method="GET", data=None, raw=False):
    """调 API。path 以 / 开头，相对本仓库。"""
    url = path if path.startswith("http") else API + "/repos/%s%s" % (REPO, path)
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(url, method=method, data=body, headers={
        "Authorization": "Bearer " + token(),
        "Accept": "application/vnd.github+json",
        "Content-Type": "application/json",
        "User-Agent": "who-ate-my-rice-tools",
    })
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            blob = r.read()
            return blob if raw else (json.loads(blob) if blob else None)
    except urllib.error.HTTPError as e:
        detail = e.read()[:300].decode("utf-8", "replace")
        sys.exit("HTTP %d  %s\n%s" % (e.code, url, detail))


# ---------- Release ----------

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


# ---------- CI ----------

def _runs(limit=10):
    return call("/actions/runs?per_page=%d" % limit)["workflow_runs"]


def _pick_run(run_id):
    if run_id in (None, "latest"):
        runs = _runs(1)
        if not runs:
            sys.exit("没有运行记录")
        return runs[0]
    return call("/actions/runs/%s" % run_id)


def ci_list(limit=10):
    for r in _runs(limit):
        print("%-12s %-10s %-9s %-22s %s"
              % (r["id"], r["head_branch"] or r["head_sha"][:7],
                 r["status"] + ("/" + r["conclusion"] if r["conclusion"] else ""),
                 (r["created_at"] or "")[:19].replace("T", " "),
                 (r["display_title"] or "")[:40]))


def ci_status(run_id=None):
    run = _pick_run(run_id)
    print("run %s  %s/%s  %s" % (run["id"], run["status"],
                                 run.get("conclusion") or "-", run.get("html_url")))
    for job in call("/actions/runs/%s/jobs" % run["id"])["jobs"]:
        mark = {"success": "✓", "failure": "✗", "cancelled": "–"}.get(job.get("conclusion"), "·")
        print("  %s %-22s %-10s %s" % (mark, job["name"], job.get("conclusion") or job["status"],
                                       (job.get("started_at") or "")[:19].replace("T", " ")))
        for step in job.get("steps") or []:
            if step.get("conclusion") in ("failure", "cancelled"):
                print("      ✗ 步骤失败：%s" % step["name"])


def _download_logs(run_id):
    """日志是重定向到签名 URL 的 zip，先拿 Location 再匿名下载，避免把令牌带给 CDN。"""
    url = "%s/repos/%s/actions/runs/%s/logs" % (API, REPO, run_id)

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **kw):
            return None

    opener = urllib.request.build_opener(NoRedirect)
    req = urllib.request.Request(url, headers={
        "Authorization": "Bearer " + token(), "User-Agent": "who-ate-my-rice-tools"})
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
    run = _pick_run(run_id)
    blob = _download_logs(run["id"])
    zf = zipfile.ZipFile(io.BytesIO(blob))
    names = sorted(zf.namelist())
    if job:
        names = [n for n in names if job.lower() in n.lower()]
        if not names:
            sys.exit("没有匹配 %r 的日志，可选：\n  %s" % (job, "\n  ".join(sorted(zf.namelist())[:20])))
    for name in names:
        text = zf.read(name).decode("utf-8", "replace")
        lines = text.splitlines()
        print("=" * 70)
        print(name)
        print("=" * 70)
        for line in lines[-tail:]:
            print(line)


def ci_cancel(run_id):
    call("/actions/runs/%s/cancel" % run_id, "POST", {})
    print("已请求取消 run %s" % run_id)


def ci_rerun(run_id, failed_only=False):
    path = "/actions/runs/%s/%s" % (run_id, "rerun-failed-jobs" if failed_only else "rerun")
    call(path, "POST", {})
    print("已请求重跑 run %s%s" % (run_id, "（只跑失败的 job）" if failed_only else ""))


def main():
    ap = argparse.ArgumentParser(description="GitHub 操作（Release / CI）")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("release-view", help="看某个 tag 的 Release")
    p.add_argument("tag")

    p = sub.add_parser("release-edit", help="改 Release 标题或说明")
    p.add_argument("tag")
    p.add_argument("--title")
    p.add_argument("--notes-file")

    p = sub.add_parser("ci")
    p.add_argument("action", choices=["list", "status", "logs", "cancel", "rerun"])
    p.add_argument("run_id", nargs="?")
    p.add_argument("--job", help="只看名字含该关键字的 job 日志")
    p.add_argument("--tail", type=int, default=80, help="每个 job 打印末尾多少行")
    p.add_argument("--failed-only", action="store_true", help="rerun 时只跑失败的 job")
    p.add_argument("--limit", type=int, default=10, help="list 显示多少条")

    a = ap.parse_args()
    if a.cmd == "release-view":
        release_view(a.tag)
    elif a.cmd == "release-edit":
        release_edit(a.tag, a.title, a.notes_file)
    else:
        if a.action == "list":
            ci_list(a.limit)
        elif a.action == "status":
            ci_status(a.run_id)
        elif a.action == "logs":
            ci_logs(a.run_id, a.job, a.tail)
        elif a.action == "cancel":
            ci_cancel(a.run_id)
        elif a.action == "rerun":
            ci_rerun(a.run_id, a.failed_only)
    return 0


if __name__ == "__main__":
    sys.exit(main())
