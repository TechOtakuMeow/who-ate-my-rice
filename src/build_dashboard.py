# -*- coding: utf-8 -*-
# 白饭账本 · who-ate-my-rice
# Copyright (C) 2026 TechOtakuMeow
# SPDX-License-Identifier: GPL-3.0-or-later

"""
扫描 ~/.workbuddy/projects 下的会话日志，生成单文件可视化面板 token_dashboard.html。

    python build_dashboard.py
"""
import base64
import datetime
import fnmatch
import glob
import json
import os
import re
import shutil
import sqlite3
import struct
import sys
import tomllib
from collections import defaultdict

# 输出统一走 UTF-8。Windows 控制台默认 GBK，print 到「✓」这类符号会抛
# UnicodeEncodeError（脚本因此以非零码退出），中文提示也会变成乱码。
# launcher 是按 UTF-8 读子进程输出的，这里改掉两边才对得上。
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

def _src_dir():
    """只读资源所在目录。

    源码运行是脚本目录；PyInstaller 打包后 __file__ 指向临时解压目录，
    pricing.toml 在那里，但产物不能往那儿写（运行结束就被删）。
    """
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(sys.executable)))
    return os.path.dirname(os.path.abspath(__file__))


APP_DIR = "WhoAteMyRice"


def _data_dir():
    """面板与快照的固定位置，跟程序装在哪无关。

    同一台机器上装了技能、又另外解压了发行包时，两边读写同一份：
    快照不会因为你换目录、装第二个版本、或者挪走旧安装而丢。
    旧版本写在安装目录里，第一次跑到新位置时会自动搬一次。

        Windows   %USERPROFILE%\\WhoAteMyRice\\
        macOS     ~/Library/Application Support/WhoAteMyRice/
        Linux     $XDG_DATA_HOME（默认 ~/.local/share）/who-ate-my-rice/

    WBTD_DATA_DIR 可以整体改到别处，留给测试和特殊布局。
    """
    override = os.environ.get("WBTD_DATA_DIR")
    if override:
        return os.path.abspath(override)
    home = os.path.expanduser("~")
    if os.name == "nt":
        return os.path.join(home, APP_DIR)
    if sys.platform == "darwin":
        return os.path.join(home, "Library", "Application Support", APP_DIR)
    return os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.join(home, ".local", "share"),
                        "who-ate-my-rice")


def _work_dir():
    """可写目录：面板产物放这里。

    默认就是 _data_dir() 那个固定位置，不随安装位置变。
    两种模式都认 WBTD_OUT——生成演示图、把产物放到指定目录时用得上，
    显式指定时快照也跟着过去，测试不会碰到真实数据。
    """
    explicit = os.environ.get("WBTD_OUT")
    if explicit:
        return os.path.normpath(explicit)
    return _data_dir()


def _repo_root():
    """仓库根。源码运行时脚本在 <仓库>/src/ 下，往上数一层；
    发行包里脚本和 build_dashboard.py 平铺在包根，没有再上一层的概念。
    打包后（PyInstaller）没有仓库，退回可执行文件所在目录。

    别无条件往上数两层：发行包那样会算到「包的父目录」，遗漏检测只好
    递归扫外面的整个目录（解压到 D:\\ 根就是扫整盘），还把包外的日志
    误报成「未统计」。
    """
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    here = os.path.dirname(os.path.abspath(__file__))
    if os.path.basename(here) == "src":
        return os.path.dirname(here)
    return here


def _workbuddy_root():
    """WorkBuddy 的会话日志根目录。

    Windows 上确认是 ~/.workbuddy/projects；macOS / Linux 没条件实测，
    按「应用自管点目录 → macOS 惯例 → Linux 惯例」的顺序探测，
    哪个存在用哪个。环境变量 WBTD_ROOT 始终优先。
    """
    explicit = os.environ.get("WBTD_ROOT")
    if explicit:
        return os.path.normpath(explicit)
    candidates = [
        "~/.workbuddy/projects",
        "~/Library/Application Support/WorkBuddy/projects",
        "~/.config/WorkBuddy/projects",
    ]
    for c in candidates:
        p = os.path.expanduser(c)
        if os.path.isdir(p):
            return os.path.normpath(p)
    # 都没找到时返回首选路径，报错信息里指出来更直观
    return os.path.normpath(os.path.expanduser(candidates[0]))


SRC_DIR = _src_dir()
WORK_DIR = _work_dir()

ROOT = _workbuddy_root()
OUT = os.path.join(WORK_DIR, "token_dashboard.html")

# 价格表：默认读资源目录下的 pricing.toml，可用环境变量指向别处。
PRICING_PATH = os.environ.get("WBTD_PRICING") or os.path.join(SRC_DIR, "pricing.toml")

# 归档目录：<包目录>/archive/<批次>/<会话>.jsonl，源码模式则是仓库上一级。
# 会话被移出 ~/.workbuddy/projects 后仍应计入统计，否则历史消费会凭空消失。
# 固定数据目录里不放 archive——它是用户自己的日志归档，跟着安装位置走：
#   源码    <仓库上一级>/archive（工作区层，与旧行为一致）
#   发行包  <包根>/archive；打包产物是 <exe 所在目录>/archive
# 不存在就自动跳过。
if getattr(sys, "frozen", False) or os.path.basename(os.path.dirname(os.path.abspath(__file__))) != "src":
    ARCHIVE_ROOT = os.path.join(_repo_root(), "archive")
else:
    ARCHIVE_ROOT = os.path.join(os.path.dirname(_repo_root()), "archive")


def scan_roots():
    """返回扫描根列表。顺序决定去重优先级：越靠前越优先（实时日志优先于归档）。"""
    roots = [ROOT]
    extra = os.environ.get("WBTD_EXTRA_ROOTS")
    if extra:
        roots += [p.strip() for p in extra.split(os.pathsep) if p.strip()]
    elif os.path.isdir(ARCHIVE_ROOT):
        # archive/<批次>/<会话>.jsonl 与 projects/<项目>/<会话>.jsonl 层级一致，
        # 所以直接把 archive 整个作为根，而不是逐个批次目录。
        roots.append(ARCHIVE_ROOT)
    return roots


_SID_CACHE = {}


def session_id_of(path):
    """取会话 id：优先读日志内容里的 sessionId，改名后仍能识别；取不到再退回文件名。

    只用文件名做键的话，用户复制一份再改个名字就会被当成两个会话重复计数。
    """
    if path in _SID_CACHE:
        return _SID_CACHE[path]
    sid = None
    try:
        with open(path, encoding="utf-8", errors="ignore") as f:
            for i, line in enumerate(f):
                if i >= 6:
                    break
                if '"session-meta"' in line:
                    m = re.search(r'"sessionId"\s*:\s*"([^"]+)"', line)
                    if m:
                        sid = m.group(1)
                        break
    except Exception:
        pass
    sid = sid or os.path.basename(path)[:-6]
    _SID_CACHE[path] = sid
    return sid


def collect_log_files():
    """扫每个根下的 */*.jsonl，同一会话只保留一份。

    多份候选时的优先级：实时目录 > 归档目录；文件名与会话 id 一致 > 被改过名；
    最后比修改时间取新的。返回 (files, archived_paths)。
    """
    found = {}
    for r in scan_roots():
        is_arch = os.path.abspath(r) == os.path.abspath(ARCHIVE_ROOT)
        for p in sorted(glob.glob(os.path.join(r, "*", "*.jsonl"))):
            found.setdefault(session_id_of(p), []).append((p, is_arch))

    files, archived = [], set()
    for sid, cands in found.items():
        best = min(cands, key=lambda c: (
            1 if c[1] else 0,                                    # 归档靠后
            0 if os.path.basename(c[0]) == sid + ".jsonl" else 1,  # 原名优先
            -os.path.getmtime(c[0]),                             # 新的优先
        ))
        files.append(best[0])
        if best[1]:
            archived.add(best[0])
    return sorted(files), archived


PROJECT_ROOT = _repo_root()


def looks_like_session(path):
    """粗判一个 .jsonl 是不是 WorkBuddy 会话日志。

    只读前几行，不解析整文件。会话日志首行是 {"type":"session-meta",...}，
    老版本没有该行时退化为「同时含 providerData 和 usage」。
    """
    try:
        with open(path, encoding="utf-8", errors="ignore") as f:
            for i, line in enumerate(f):
                if i >= 6:
                    break
                if '"session-meta"' in line:
                    return True
                if '"providerData"' in line and '"usage"' in line:
                    return True
    except Exception:
        return False
    return False


def audit_db(scanned_sids):
    """用 WorkBuddy 自己的 workbuddy.db 做交叉校验，比按文件特征猜可靠得多。

    只读，失败就返回 None——数据库路径、表结构都可能随版本变，不能因此让工具崩掉。
    校验内容：数据库里「未删除」的会话，日志是否都找到了。
    """
    db = os.path.join(os.path.dirname(ROOT), "workbuddy.db")
    if not os.path.exists(db):
        return None
    try:
        con = sqlite3.connect("file:%s?mode=ro" % db.replace("\\", "/"), uri=True)
        rows = list(con.execute("SELECT id, title, status, deleted_at FROM sessions"))
        con.close()
    except Exception:
        return None

    missing = []
    for sid, title, status, deleted in rows:
        # 已软删除的会话，日志被 WorkBuddy 清掉属正常，不算缺失
        if deleted or sid in scanned_sids:
            continue
        missing.append({"id": sid, "title": title or "", "status": status or ""})
    return {
        "total": len(rows),
        "active": sum(1 for r in rows if not r[3]),
        "missing": missing,
    }


# ---------- 历史快照 / 解析缓存 ----------
# 日志不是永久数据：WorkBuddy 删会话时会清日志、清理软件会扫走、用户也会手动删。
# 每次运行把「解析后的每轮用量」存一份，日志没了历史统计也不会跟着消失。
# 只存解析结果，不存原始日志，体积约为原始日志的百分之一。
#
# 同一个文件顺带当解析缓存用：条目里记了来源文件的 size 与纳秒 mtime，
# 下一轮只要两者都没变，就跳过重读整个 jsonl 直接复用轮次。
# 长期不用的会话和归档会话占了日志体积的绝大部分，这一跳过就是几秒。
SNAPSHOT_PATH = (os.environ.get("WBTD_SNAPSHOT")
                 or os.path.join(WORK_DIR, "wb_snapshot.json"))


def _norm_round(r):
    """把轮次记录统一成 7 项：时间、命中、未命中、输出、积分、日期、模型。

    金额不存——它绑定的是当时的价目，价格表改过之后那个数字就是错的，
    所以每次都按当前价目重算。v1 的快照是 9 项（末尾多了两份金额），
    这里顺手剥掉，老文件照样能读。
    """
    if len(r) >= 8:
        return [r[0], r[1], r[2], r[3], r[4], r[6], r[7]]
    return list(r)


def _migrate_snapshot():
    """老版本把快照写在安装目录，升级后第一次跑到固定位置时搬一次。

    只在用默认路径时做：WBTD_SNAPSHOT 被显式指定，说明调用方自己管文件，
    不要拿真实数据去污染它（make_preview 就是拿临时目录跑演示数据）。
    旧文件不删，万一迁移后后悔了还能找回来。
    """
    if os.environ.get("WBTD_SNAPSHOT") or os.path.exists(SNAPSHOT_PATH):
        return
    here = os.path.dirname(os.path.abspath(__file__))
    for old in (os.path.join(here, "wb_snapshot.json"),
                os.path.join(os.getcwd(), "wb_snapshot.json")):
        if os.path.abspath(old) == os.path.abspath(SNAPSHOT_PATH) or not os.path.isfile(old):
            continue
        try:
            os.makedirs(os.path.dirname(SNAPSHOT_PATH), exist_ok=True)
            shutil.copy2(old, SNAPSHOT_PATH)
            print("  快照已迁到固定位置: " + SNAPSHOT_PATH)
        except Exception as e:
            print("  ⚠ 快照迁移失败（%s），这一轮按无快照处理: %s" % (old, e))
        return


def snapshot_load():
    """读快照。主文件坏了就退回上一次的备份，都读不到才当空快照。

    快照是「日志丢了以后唯一的指望」，所以损坏不能静默变成空：
    退回 .bak 至少保住上一次的数据，同时打一行提示。
    """
    for path in (SNAPSHOT_PATH, SNAPSHOT_PATH + ".bak"):
        try:
            with open(path, encoding="utf-8") as f:
                obj = json.load(f)
            if isinstance(obj, dict) and isinstance(obj.get("sessions"), dict):
                if path != SNAPSHOT_PATH:
                    print("  ⚠ 快照主文件损坏，已退回备份 %s" % os.path.basename(path))
                return obj
        except FileNotFoundError:
            continue
        except Exception as e:
            print("  ⚠ 快照读取失败（%s）: %s" % (os.path.basename(path), e))
    return {"version": 1, "sessions": {}}


def snapshot_save(obj):
    """写快照：临时文件 → 原子替换 → 留一份 .bak。

    临时文件带 pid，两个实例同时跑也不会互相踩坏；
    替换前先把旧文件留成 .bak，写坏了还能退回去。
    """
    tmp = "%s.%d.tmp" % (SNAPSHOT_PATH, os.getpid())
    try:
        os.makedirs(os.path.dirname(SNAPSHOT_PATH) or ".", exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
        if os.path.exists(SNAPSHOT_PATH):
            try:
                os.replace(SNAPSHOT_PATH, SNAPSHOT_PATH + ".bak")
            except Exception:
                pass
        os.replace(tmp, SNAPSHOT_PATH)
        return True
    except Exception as e:
        print("  ⚠ 快照写入失败: %s" % e)
        try:
            os.remove(tmp)
        except Exception:
            pass
        return False


def _ingest(raw_rounds, path, agg, by_day, by_model, model_day, unpriced, priced_models):
    """把会话的逐轮记录并进各项汇总，返回给前端用的 9 项明细。

    三个来源共用这一段：实时日志新解析的、解析缓存命中的、日志已删从快照补回的。
    金额在这里统一按当前价目重算——缓存里存的是 token 不是钱，价格表改过之后
    历史金额会跟着变，这是对的。

    分时定价要知道每条记录落在哪个时段，所以时间戳缺失的用文件 mtime 兜底
    （文件也没了就是 0，按 off 档算）。
    """
    rows = []
    mtime = None
    for r in raw_rounds:
        r = _norm_round(r)
        ts, hit, miss, out, credit, d, model = (int(r[0]), r[1], r[2], r[3],
                                                r[4], r[5], r[6])
        if ts:
            dt_obj = datetime.datetime.fromtimestamp(ts / 1000)
        else:
            if mtime is None:
                try:
                    mtime = os.path.getmtime(path) if path else 0
                except OSError:
                    mtime = 0
            dt_obj = datetime.datetime.fromtimestamp(mtime)

        cost, cost_full = api_cost(hit, miss, out, model, dt_obj)
        if cost is None:                       # 价格表里没有这个模型：只记 token，不计钱
            unpriced["calls"] += 1
            unpriced["tokens"] += hit + miss + out
            unpriced["models"].add(model)
            cost = cost_full = 0.0
        else:
            priced_models.add(model)

        ptotal = hit + miss
        rows.append([ts, hit, miss, out, round(credit, 4), round(cost, 4), d, model,
                     round(cost_full, 4)])
        agg["hit"] += hit
        agg["miss"] += miss
        agg["prompt"] += ptotal
        agg["out"] += out
        agg["credit"] += credit
        agg["cost"] += cost
        agg["cost_full"] += cost_full
        agg["calls"] += 1
        bd = by_day[d]
        bd["prompt"] += ptotal
        bd["hit"] += hit
        bd["miss"] += miss
        bd["out"] += out
        bd["credit"] += credit
        bd["cost"] += cost
        bd["cost_full"] += cost_full
        bd["calls"] += 1
        bm = by_model[model]
        bm["prompt"] += ptotal
        bm["hit"] += hit
        bm["miss"] += miss
        bm["out"] += out
        bm["credit"] += credit
        bm["cost"] += cost
        bm["calls"] += 1
        md = model_day[model][d]
        md["hit"] += hit
        md["miss"] += miss
        md["out"] += out
        md["credit"] += credit
        md["cost"] += cost
        md["calls"] += 1
    return rows


def audit_scan(scanned_sids=None):
    """数据自检：让工具自己回答「有没有该统计却漏掉的日志」。

    覆盖两类问题，都不依赖用户口头说明：
      1. 遗漏——磁盘上存在会话日志，但不在扫描形状（<根>/<一层>/<会话>.jsonl）里；
      2. 重复——同一会话 id 出现在多个扫描根，去重后只算一次，但要提示用户。
    """
    roots = scan_roots()
    root_info, sid_paths = [], {}
    for r in roots:
        exists = os.path.isdir(r)
        hits = sorted(glob.glob(os.path.join(r, "*", "*.jsonl"))) if exists else []
        root_info.append({
            "path": r,
            "exists": exists,
            "files": len(hits),
            "archive": os.path.abspath(r) == os.path.abspath(ARCHIVE_ROOT),
        })
        for p in hits:
            sid_paths.setdefault(session_id_of(p), []).append(p)

    duplicates = [{"sid": s, "paths": ps} for s, ps in sorted(sid_paths.items()) if len(ps) > 1]
    scanned_abs = {os.path.abspath(p) for ps in sid_paths.values() for p in ps}

    # 遗漏检测只在两个「用户可能手动摆放」的范围内进行：
    #   项目目录（归档放错层级/放错子目录）+ projects 下（直接丢在项目层）
    # 不扫 ~/.workbuddy/workspace 等内部目录——那里存的是会话快照副本，
    # 按内容特征会被误判成遗漏。
    orphans, seen_orphan = [], set()
    search_dirs = [PROJECT_ROOT, ROOT]
    for base in search_dirs:
        if not os.path.isdir(base):
            continue
        for p in glob.glob(os.path.join(base, "**", "*.jsonl"), recursive=True):
            ap = os.path.abspath(p)
            if ap in scanned_abs or ap in seen_orphan:
                continue
            if looks_like_session(p):
                seen_orphan.add(ap)
                orphans.append(ap)

    return {
        "roots": root_info,
        "duplicates": duplicates,
        "orphans": sorted(orphans),
        "db": audit_db(scanned_sids if scanned_sids is not None else set(sid_paths)),
    }


def parse_usage(o):
    msg = o.get("message") or {}
    u = msg.get("usage") or {}
    prov = o.get("providerData") or {}
    raw = prov.get("rawUsage") or {}
    pdu = prov.get("usage") or {}

    if not (u or raw or pdu):
        return None

    credit = float(raw.get("credit") or 0)

    # 注意：不能用 raw.prompt_tokens 当总量。早期日志该字段缺失或口径不一致，
    # 统一用 hit + miss 保证自洽，且与单条记录可核对。
    if raw.get("prompt_cache_hit_tokens") is not None and raw.get("prompt_cache_miss_tokens") is not None:
        hit = int(raw.get("prompt_cache_hit_tokens") or 0)
        miss = int(raw.get("prompt_cache_miss_tokens") or 0)
        write = int(raw.get("prompt_cache_write_tokens") or 0)
        out = int(raw.get("completion_tokens") or u.get("output_tokens") or 0)
        return hit, miss, write, hit + miss, out, credit

    cached = (raw.get("prompt_tokens_details") or {}).get("cached_tokens")
    if cached is None:
        cached = (pdu.get("inputTokensDetails") or {}).get("cached_tokens")
    if cached is not None:
        total = int(raw.get("prompt_tokens") or pdu.get("inputTokens") or u.get("input_tokens") or 0)
        out = int(raw.get("completion_tokens") or pdu.get("outputTokens") or u.get("output_tokens") or 0)
        hit = int(cached)
        return hit, max(total - hit, 0), 0, total, out, credit

    cr = raw.get("cache_read_input_tokens")
    if cr is None:
        cr = u.get("cache_read_input_tokens")
    if cr is not None:
        inp = int(u.get("input_tokens") or raw.get("prompt_tokens") or 0)
        cw = int(raw.get("cache_creation_input_tokens") or 0)
        out = int(u.get("output_tokens") or raw.get("completion_tokens") or 0)
        hit, miss = int(cr), inp + cw
        return hit, miss, cw, hit + miss, out, credit

    return None


def clean_project(name):
    """把日志目录名还原成人能认的来源。目录名由完整路径转义而来，
    形如 c-Users-someone-Desktop-项目名 / c-Users-someone-WorkBuddy-2026-01-01-09-00-00。
    不绑定具体用户名或盘符。"""
    if "Desktop-" in name:
        return name.split("Desktop-")[-1]
    if "WorkBuddy-spaces-" in name:
        tail = name.split("WorkBuddy-spaces-")[-1].replace("_", "-")
        return "space " + tail[:10]
    m = re.search(r"WorkBuddy-(\d{4}-\d{2}-\d{2}-\d{2}-\d{2}-\d{2})", name)
    if m:
        return "task " + m.group(1)[:10]
    if "WorkBuddy-main" in name:
        return "main"
    # 兜底：去掉盘符/用户名前缀，留下末段
    m = re.search(r"(?:^|[- ])(?:Desktop|Documents|Downloads)-(.+)$", name)
    if m:
        return m.group(1)
    return name


def load_sidebar_titles():
    """侧边栏快照里的标题（可能是用户改过的），优先级高于日志里的 aiTitle。"""
    titles = {}
    pattern = os.path.expanduser("~/.workbuddy/*/sidebar-list-snapshot.json")
    for p in glob.glob(pattern):
        try:
            with open(p, encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            continue
        for it in data.get("items", []):
            sid, t = it.get("id"), it.get("title")
            if sid and t:
                titles[sid] = t
    return titles


# ---------------------------------------------------------------
# 价格引擎：单价全部来自 pricing.toml，代码里不写死任何厂商价。
# 匹配不到就返回 None，由调用方标成「未定价」——宁可空着，也不猜。
# ---------------------------------------------------------------

# pricing.toml 缺失或损坏时的兜底：只保证程序不崩，不保证价格准。
_FALLBACK_PRICING = {
    "meta": {"schema": 1, "updated": "", "usd_cny": 7.2, "usd_cny_date": ""},
    "models": {
        "deepseek-flash": {
            "match": ["*deepseek*flash*"], "vendor": "deepseek", "currency": "CNY",
            "peak": {"cache_hit": 0.04, "input": 2.0, "output": 8.0},
            "off": {"cache_hit": 0.02, "input": 1.0, "output": 4.0},
            "updated": "",
        },
        "deepseek-pro": {
            "match": ["*deepseek*pro*"], "vendor": "deepseek", "currency": "CNY",
            "peak": {"cache_hit": 0.30, "input": 9.0, "output": 27.0},
            "off": {"cache_hit": 0.15, "input": 4.5, "output": 13.5},
            "updated": "",
        },
    },
}


def load_pricing(path=None):
    """读价格表，返回 (pricing, 来源说明)。失败时退回内置最小集。"""
    path = path or PRICING_PATH
    try:
        with open(path, "rb") as f:
            data = tomllib.load(f)
        if not isinstance(data.get("models"), dict) or not data["models"]:
            raise ValueError("价格表里没有 models 段")
        return data, os.path.basename(path)
    except FileNotFoundError:
        return _FALLBACK_PRICING, "内置默认（未找到 pricing.toml）"
    except Exception as e:                                  # noqa: BLE001
        return _FALLBACK_PRICING, "内置默认（价格表读取失败：%s）" % e


PRICING, PRICING_SOURCE = load_pricing()


def _pricing_meta():
    m = PRICING.get("meta") or {}
    return {
        "source": PRICING_SOURCE,
        "updated": str(m.get("updated") or ""),
        "usdCny": float(m.get("usd_cny") or 0) or 7.2,
        "usdCnyDate": str(m.get("usd_cny_date") or ""),
    }


# 价格表在进程内固定，元信息算一次就够（api_cost 每条记录都要读汇率）
_PRICING_META = _pricing_meta()


_MODEL_PRICE_CACHE = {}


def resolve_model(model):
    """按「精确名 → match 通配」查找价格条目，返回 (键名, 条目) 或 (None, None)。

    结果按模型名缓存。一轮构建里同一个模型名要查上万次，每次都把整张表的
    match 规则跑一遍 fnmatch，在真实日志上是十几万次调用、白花一秒多。
    价格表在进程内不会变，缓存终身有效。
    """
    name = (model or "").strip()
    if not name:
        return None, None
    cached = _MODEL_PRICE_CACHE.get(name)
    if cached is not None:
        return cached

    models = PRICING.get("models") or {}
    if name in models:
        found = (name, models[name])
    else:
        found = (None, None)
        low = name.lower()
        for key, entry in models.items():                    # 顺序即优先级
            hit = False
            for pat in entry.get("match") or []:
                if fnmatch.fnmatch(low, pat.lower()):
                    hit = True
                    break
            if hit:
                found = (key, entry)
                break
    _MODEL_PRICE_CACHE[name] = found
    return found


_DAY_CACHE = {}


def _day_str(dt):
    """日期字符串按天缓存。strftime 每条记录调一次，上万次纯属浪费。"""
    d = dt.date()
    s = _DAY_CACHE.get(d)
    if s is None:
        s = d.isoformat()
        _DAY_CACHE[d] = s
    return s


def is_peak(dt):
    if dt.weekday() >= 5:
        return False
    return (9 <= dt.hour < 12) or (14 <= dt.hour < 18)


def _tier(entry, dt):
    """取当前时段单价：写了 peak/off 才分时，否则用单一价。"""
    if "peak" in entry and "off" in entry:
        return entry["peak"] if is_peak(dt) else entry["off"]
    return entry


def api_cost(hit, miss, out, model, dt):
    """返回 (实际估算, 全部未命中的估算)，单位为人民币；模型未定价时返回 (None, None)。"""
    _key, entry = resolve_model(model)
    if not entry:
        return None, None
    p = _tier(entry, dt)
    rate = _PRICING_META["usdCny"] if str(entry.get("currency", "CNY")).upper() == "USD" else 1.0
    cost = (hit / 1e6 * float(p.get("cache_hit", 0))
            + miss / 1e6 * float(p.get("input", 0))
            + out / 1e6 * float(p.get("output", 0))) * rate
    full = ((hit + miss) / 1e6 * float(p.get("input", 0))
            + out / 1e6 * float(p.get("output", 0))) * rate
    return cost, full


def iter_records(path):
    """逐行产出可能有用量的记录。

    会话日志里七成以上是消息正文、工具调用这类与统计无关的行。整行
    json.loads 再丢掉，在真实数据上要多花近一秒——先用子串挡掉。
    用量只可能出现在 message.usage / providerData.usage / providerData.rawUsage，
    标题只出现在 aiTitle，这三个键名一个都不含的行不可能产出数据。

    按字节读、按字节筛：省掉整份文件（几百 MB）的 UTF-8 解码，
    以及每行先转成 str 的开销；命中的那三成才解码。
    """
    with open(path, "rb") as f:
        for raw in f:
            if len(raw) < 4:                       # 空行 / 只有一个换行
                continue
            if (b'"usage"' not in raw
                    and b'"rawUsage"' not in raw
                    and b'"aiTitle"' not in raw):
                continue
            try:
                yield json.loads(raw.decode("utf-8", "ignore"))
            except Exception:
                continue


def parse_session_file(path):
    """解析一个会话日志，返回 (轮次记录, ai 标题)。

    轮次只留 7 项：时间、命中、未命中、输出、积分、日期、模型。
    金额不在这里算——它由 _ingest 按当前价目统一算，这样缓存下来的解析结果
    不会因为 price 表更新而过期。
    """
    rounds = []
    ai_title = None
    for o in iter_records(path):
        if o.get("type") == "ai-title" and o.get("aiTitle"):
            ai_title = o["aiTitle"]              # 后出现的覆盖前面的
            continue
        got = parse_usage(o)
        if not got:
            continue
        hit, miss, write, ptotal, out, credit = got
        ts = o.get("timestamp") or 0
        model = (o.get("providerData") or {}).get("model") or "unknown"
        dt_obj = (datetime.datetime.fromtimestamp(ts / 1000) if ts
                  else datetime.datetime.fromtimestamp(os.path.getmtime(path)))
        rounds.append([int(ts), hit, miss, out, round(credit, 4), _day_str(dt_obj), model])
    rounds.sort(key=lambda r: r[0])
    return rounds, ai_title


# ---------- DeepSeekHarness ----------
def dsh_cache_dir():
    """DSH 的会话投影缓存目录，不存在返回 None。

    Windows 上确认在 ~/.dsh；macOS / Linux 同样没条件实测，按候选顺序探测。
    桌面版和命令行版共用 ~/.dsh，所以它排第一位。
    """
    explicit = os.environ.get("WBTD_DSH_ROOT")
    if explicit:
        return explicit if os.path.isdir(explicit) else None
    tail = os.path.join("storages", "session_projcache", "sessions")
    candidates = [
        os.path.join("~/.dsh", tail),
        os.path.join("~/Library/Application Support/@deepseek-ai/dsh-desktop", tail),
        os.path.join("~/.config/@deepseek-ai/dsh-desktop", tail),
    ]
    for c in candidates:
        p = os.path.expanduser(c)
        if os.path.isdir(p):
            return p
    return None


def collect_dsh_sessions():
    """读取 DeepSeekHarness 的会话缓存。

    DSH 只保留会话级累计（tokenUsage.totals），没有逐轮记录，
    所以每个会话压成一条汇总记录，时间取会话创建时刻。

    原始记录是 session.v4.jsonl.zstd，zstd 解压要到 Python 3.14 才进标准库，
    这里不碰它——投影缓存里已经有同样的数字。
    """
    root = dsh_cache_dir()
    if not root:
        return []
    out = []
    for f in sorted(glob.glob(os.path.join(root, "session-*.json"))):
        try:
            with open(f, encoding="utf-8") as fh:
                rec = json.load(fh).get("record") or {}
            rows = rec.get("rows") or {}
            ident = rec.get("identity") or {}
            totals = ((rows.get("tokenUsage") or {}).get("val") or {}).get("totals") or {}
            last = ((rows.get("modelSelection") or {}).get("val") or {}).get("lastUsed") or {}
            title = (rows.get("title") or {}).get("val") or ""
            hit = int(totals.get("cacheReadTokens") or 0)
            miss = int(totals.get("uncachedInputTokens") or 0)
            out_tok = int(totals.get("outputTokens") or 0)
            if not (hit or miss or out_tok):
                continue                      # 空会话，跳过
            ts = int(ident.get("createdAt") or 0)
            if not ts:
                ts = int(os.path.getmtime(f) * 1000)
            out.append({
                "id": os.path.basename(f).replace("session-", "").replace(".json", "")[:8],
                "title": title if isinstance(title, str) and title.strip() else "DSH 会话",
                "model": last.get("model") or "unknown",
                "provider": last.get("provider") or "",
                "hit": hit, "miss": miss, "out": out_tok, "ts": ts,
            })
        except Exception:
            continue                          # 单个文件坏了不影响整体
    return out


def favicon_uri():
    """从 icon.ico 里切一帧 PNG 出来，内联成 data URI。

    面板必须是单文件、不引用任何外部资源，所以图标只能内联。
    ICO 里各尺寸的帧本身就是 PNG，按目录表切出来即可，不需要图像库。
    """
    try:
        with open(os.path.join(SRC_DIR, "icon.ico"), "rb") as f:
            raw = f.read()
        _res, typ, cnt = struct.unpack_from("<HHH", raw, 0)
        if typ != 1 or not cnt:
            return ""
        frames = {}
        for i in range(cnt):
            w, _h, _c, _r, _p, _b, size, off = struct.unpack_from("<BBBBHHII", raw, 6 + i * 16)
            chunk = raw[off:off + size]
            if chunk[:8] == b"\x89PNG\r\n\x1a\n":
                frames[w or 256] = chunk
        # 64 足够 HiDPI 标签页，再大只是白占体积
        for want in (64, 48, 32, 256, 16):
            if want in frames:
                return "data:image/png;base64," + base64.b64encode(frames[want]).decode()
        if frames:
            return "data:image/png;base64," + base64.b64encode(frames[max(frames)]).decode()
    except Exception:
        pass
    return ""


def _attr(text):
    """转义进 HTML 属性；换行写成 &#10;，浏览器才会在 title 里分行显示。"""
    out = (str(text).replace("&", "&amp;")
                    .replace("<", "&lt;")
                    .replace(">", "&gt;")
                    .replace('"', "&quot;"))
    return out.replace("\n", "&#10;")


def unpriced_badge(pf):
    """右上角「N 次调用未定价」红标。悬停给出原因和处理办法。

    这些调用的 token 照算，只是金额算不出来——宁可空着也不猜，
    所以它们不进「API 消费」。不说清楚的话，用户只会看到金额偏小却不知道为什么。
    """
    n = pf.get("unpricedCalls") or 0
    if not n:
        return ""
    models = pf.get("unpricedModels") or []
    shown = "、".join(models[:5]) + ("…" if len(models) > 5 else "")
    tokens = pf.get("unpricedTokens") or 0

    lines = [
        "为什么会有这个提示",
        "这 %d 次调用用到的模型，在 pricing.toml 里没有匹配到价格。" % n,
        "token 照常统计，但金额算不出来——宁可空着也不猜，",
        "所以它们没有算进「API 消费」，金额会偏小。",
        "",
        "涉及的模型：" + (shown or "（未记录）"),
        "未计价 token：%s" % format(tokens, ","),
        "",
        "怎么解决",
        "1. 打开同目录的 pricing.toml，在末尾加一段 [models.\"自定义键名\"]",
        "2. match 写模型名或通配（如 [\"*deepseek*v4*\"]），从上往下先命中先用",
        "3. 填 cache_hit / input / output 三个单价（元/百万 token）",
        "4. updated 写当天日期，保存后重新运行本工具",
        "",
        "查不到准确单价就先填 0：金额仍然偏低，但至少不会漏掉这些调用。",
    ]
    return ('<span class="pn-warn" title="%s">⚠ %d 次调用未定价</span>'
            % (_attr("\n".join(lines)), n))


def main():
    _migrate_snapshot()
    files, archived_paths = collect_log_files()
    # 没有 WorkBuddy 日志不代表没数据——用户可能只装了 DeepSeekHarness。
    # DSH 的数据来自 ~/.dsh，跟 ROOT 没有关系，所以先把它收上来一起判断。
    dsh_sessions = collect_dsh_sessions()
    if not files and not dsh_sessions:
        print("没有找到任何用量数据")
        print("  WorkBuddy 日志目录: " + ROOT + ("（不存在）" if not os.path.isdir(ROOT) else "（空的）"))
        dsh_dir = dsh_cache_dir()
        print("  DSH 缓存目录: " + (dsh_dir if dsh_dir else "未找到 ~/.dsh/storages/session_projcache"))
        print("如果你确实在用其中某个工具，检查上面的路径是否与实际安装位置一致。")
        return 1

    sessions = []
    by_day = defaultdict(lambda: defaultdict(int))
    by_model = defaultdict(lambda: defaultdict(int))
    model_day = defaultdict(lambda: defaultdict(lambda: defaultdict(int)))
    model_kind = {}
    totals = defaultdict(int)
    sidebar_titles = load_sidebar_titles()
    # 未定价统计：这些调用算了 token，但金额算不出来
    unpriced = {"calls": 0, "tokens": 0, "models": set()}
    priced_models = set()

    store = snapshot_load()
    store_sessions = store.get("sessions")
    if not isinstance(store_sessions, dict):
        store_sessions = store["sessions"] = {}
    reused = 0

    for path in files:
        project = clean_project(os.path.basename(os.path.dirname(path)))
        if path in archived_paths:
            project = "归档 · " + project
        sid = session_id_of(path)
        agg = defaultdict(int)

        # 文件指纹 = size + 纳秒级 mtime。两者都没变，说明日志没被追加过，
        # 直接用上次解析出来的轮次，不必再读一遍文件。长期不用的会话和归档
        # 会话占了日志体积的绝大部分，跳过它们就是几秒的差别。
        try:
            stt = os.stat(path)
        except OSError:
            stt = None
        rec = store_sessions.get(sid)
        raw = None
        ai_title = None
        if (rec is not None and stt is not None and rec.get("rounds")
                and rec.get("size") == stt.st_size
                and rec.get("mtime") == stt.st_mtime_ns):
            raw = rec["rounds"]
            ai_title = rec.get("aiTitle")
            if rec.get("file") != path:        # 归档移动后路径变了，跟着更新
                rec["file"] = path
            reused += 1

        if raw is None:
            raw, ai_title = parse_session_file(path)
            if raw:                            # 空会话不缓存，下次重读也不贵
                store_sessions[sid] = {
                    "title": "", "project": project, "src": "wb",
                    "size": stt.st_size if stt is not None else None,
                    "mtime": stt.st_mtime_ns if stt is not None else None,
                    "file": path,
                    "aiTitle": ai_title,
                    "start": raw[0][0], "end": raw[-1][0],
                    "rounds": raw,
                }

        rounds = _ingest(raw, path, agg, by_day, by_model, model_day,
                         unpriced, priced_models)
        if not agg["calls"]:
            continue
        for k in agg:
            totals[k] += agg[k]
        sessions.append({
            "id": sid[:8],
            "sid": sid,
            "title": sidebar_titles.get(sid) or ai_title or ("未命名 · " + project),
            "project": project,
            "calls": agg["calls"],
            "prompt": agg["prompt"],
            "hit": agg["hit"],
            "miss": agg["miss"],
            "out": agg["out"],
            "credit": round(agg["credit"], 2),
            "cost": round(agg["cost"], 2),
            "costFull": round(agg["cost_full"], 2),
            "start": rounds[0][0],
            "end": rounds[-1][0],
            "rounds": rounds,
        })

    # ---------- 并入 DeepSeekHarness 的用量 ----------
    # DSH 走 DeepSeek 官方账号按 token 实付，不涉及 WorkBuddy 积分，
    # 所以 credit 恒为 0，后面按模型累计积分判定时会自动归到「直连」。
    for ds in dsh_sessions:
        dt_obj = datetime.datetime.fromtimestamp(ds["ts"] / 1000)
        d = _day_str(dt_obj)
        model = ds["model"]
        cost, cost_full = api_cost(ds["hit"], ds["miss"], ds["out"], model, dt_obj)
        if cost is None:
            unpriced["calls"] += 1
            unpriced["tokens"] += ds["hit"] + ds["miss"] + ds["out"]
            unpriced["models"].add(model)
            cost = cost_full = 0.0
        else:
            priced_models.add(model)
        ptotal = ds["hit"] + ds["miss"]
        totals["hit"] += ds["hit"]
        totals["miss"] += ds["miss"]
        totals["prompt"] += ptotal
        totals["out"] += ds["out"]
        totals["cost"] += cost
        totals["cost_full"] += cost_full
        totals["calls"] += 1
        for k, v in (("prompt", ptotal), ("hit", ds["hit"]), ("miss", ds["miss"]),
                     ("out", ds["out"]), ("cost", cost), ("cost_full", cost_full)):
            by_day[d][k] += v
        by_day[d]["calls"] += 1
        by_model[model]["prompt"] += ptotal
        by_model[model]["hit"] += ds["hit"]
        by_model[model]["miss"] += ds["miss"]
        by_model[model]["out"] += ds["out"]
        by_model[model]["cost"] += cost
        by_model[model]["calls"] += 1
        md = model_day[model][d]
        md["hit"] += ds["hit"]
        md["miss"] += ds["miss"]
        md["out"] += ds["out"]
        md["cost"] += cost
        md["calls"] += 1
        sessions.append({
            "id": ds["id"],
            "sid": "dsh:" + ds["id"],
            "title": ds["title"],
            "project": "DeepSeekHarness",
            "src": "dsh",
            "calls": 1,
            "prompt": ptotal,
            "hit": ds["hit"],
            "miss": ds["miss"],
            "out": ds["out"],
            "credit": 0.0,
            "cost": round(cost, 2),
            "costFull": round(cost_full, 2),
            "start": ds["ts"],
            "end": ds["ts"],
            "rounds": [[ds["ts"], ds["hit"], ds["miss"], ds["out"], 0.0,
                        round(cost, 4), d, model, round(cost_full, 4)]],
        })

    # ---------- 合并历史快照 ----------
    # 有日志的会话以实时数据为准，同时刷新缓存；只有日志真的没了才用存下的顶上。
    seen = set()
    for s_ in sessions:
        seen.add(s_["sid"])
        rec = store_sessions.get(s_["sid"])
        if rec is None:                        # DSH 会话：没有日志文件可做指纹
            rec = store_sessions[s_["sid"]] = {}
        rec["title"] = s_["title"]
        rec["project"] = s_["project"]
        rec["src"] = s_.get("src", "wb")
        rec["start"] = s_["start"]
        rec["end"] = s_["end"]
        rec["rounds"] = [_norm_round(r) for r in s_["rounds"]]
    restored = 0
    for sid_full, rec in store_sessions.items():
        if sid_full in seen:
            continue
        rounds = rec.get("rounds") or []
        if not rounds:
            continue
        agg = defaultdict(int)
        rows = _ingest(rounds, rec.get("file"), agg, by_day, by_model, model_day,
                       unpriced, priced_models)
        for k in agg:
            totals[k] += agg[k]
        sessions.append({
            "id": sid_full[-8:] if sid_full.startswith("dsh:") else sid_full[:8],
            "sid": sid_full,
            "title": rec.get("title") or "未命名",
            "project": rec.get("project") or "",
            "src": rec.get("src", "wb"),
            "snap": True,
            "calls": len(rows),
            "start": rec.get("start") or rows[0][0],
            "end": rec.get("end") or rows[-1][0],
            "rounds": rows,
        })
        restored += 1
    snap_saved = snapshot_save(store)

    sessions.sort(key=lambda s: s["start"])

    # 补齐中间缺失的日期，避免趋势图 X 轴失真
    if by_day:
        days_sorted = sorted(by_day)
        start = datetime.date.fromisoformat(days_sorted[0])
        end = datetime.date.fromisoformat(days_sorted[-1])
        cur = start
        while cur <= end:
            key = cur.isoformat()
            if key not in by_day:
                by_day[key] = defaultdict(int)
            cur += datetime.timedelta(days=1)

    # 计费方式按**模型累计积分**判定：有积分=走 WorkBuddy；无积分=直连实付或平台免费。
    # 不能按单条判断——个别记录 credit 为 0 会把整模型误判成直连。
    for m in list(by_model.keys()):
        if by_model[m]["credit"] > 0:
            by_model[m]["kind"] = "credit"
        elif "free" in m.lower():
            by_model[m]["kind"] = "free"
        else:
            by_model[m]["kind"] = "direct"

    for m, days_map in model_day.items():
        kind_m = by_model[m]["kind"]
        for d_, v in days_map.items():
            if kind_m == "direct":
                by_day[d_]["cost_direct"] += v["cost"]
            elif kind_m == "credit":
                by_day[d_]["prompt_credit"] += v["hit"] + v["miss"]

    totals["cost_direct"] = sum(v["cost"] for m, v in by_model.items() if v["kind"] == "direct")
    totals["cost_credit"] = sum(v["cost"] for m, v in by_model.items() if v["kind"] == "credit")
    # 「每百万积分」的分母只算扣积分模型的 input，直连/免费的不参与
    totals["prompt_credit"] = sum(v["prompt"] for m, v in by_model.items() if v["kind"] == "credit")

    today_key = datetime.date.today().isoformat()
    today_cost = by_day[today_key]["cost"] if today_key in by_day else 0.0

    data = {
        "generatedAt": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
        # 实际扫到数据的来源。前端据此决定默认展示哪个：
        # 只装一个软件就默认只显示它，两个都有才给「全部」。
        "sources": (["wb"] if files else []) + (["dsh"] if dsh_sessions else []),
        "todayCost": round(today_cost, 2),
        "archivedSessions": sum(1 for s in sessions if s["project"].startswith("归档 ·")),
        "snapshot": {
            "path": SNAPSHOT_PATH,
            "restored": restored,
            "sessions": len(store_sessions),
            "saved": snap_saved,
            "reused": reused,
        },
        "archiveRoot": ARCHIVE_ROOT if archived_paths else "",
        "audit": audit_scan({session_id_of(p) for p in files}),
        "totals": {
            "calls": totals["calls"],
            "prompt": totals["prompt"],
            "hit": totals["hit"],
            "miss": totals["miss"],
            "out": totals["out"],
            "credit": round(totals["credit"], 2),
            "cost": round(totals["cost"], 2),
            "costFull": round(totals["cost_full"], 2),
            "costDirect": round(totals["cost_direct"], 2),
            "costCredit": round(totals["cost_credit"], 2),
            "promptCredit": totals["prompt_credit"],
            "sessions": len(sessions),
        },
        "pricing": {
            "source": _pricing_meta()["source"],
            "updated": _pricing_meta()["updated"],
            "usdCny": _pricing_meta()["usdCny"],
            "usdCnyDate": _pricing_meta()["usdCnyDate"],
            "unpricedCalls": unpriced["calls"],
            "unpricedTokens": unpriced["tokens"],
            "unpricedModels": sorted(unpriced["models"]),
        },
        "byDay": [
            {
                "d": d,
                "prompt": v["prompt"],
                "hit": v["hit"],
                "miss": v["miss"],
                "out": v["out"],
                "credit": round(v["credit"], 2),
                "cost": round(v["cost"], 2),
                "costFull": round(v["cost_full"], 2),
                "costDirect": round(v["cost_direct"], 2),
                "promptCredit": v["prompt_credit"],
                "calls": v["calls"],
            }
            for d, v in sorted(by_day.items())
        ],
        "byModel": [
            {"model": m, "prompt": v["prompt"], "hit": v["hit"], "miss": v["miss"],
             "out": v["out"], "credit": round(v["credit"], 2), "cost": round(v["cost"], 2),
             "kind": v["kind"], "calls": v["calls"]}
            for m, v in sorted(by_model.items(), key=lambda kv: -kv[1]["prompt"])
        ],
        "modelDay": [
            {"m": m, "d": dd, "hit": v["hit"], "miss": v["miss"], "out": v["out"],
             "credit": round(v["credit"], 2), "cost": round(v["cost"], 4),
             "calls": v["calls"]}
            for m, days_map in model_day.items() for dd, v in days_map.items()
        ],
        "sessions": sessions,
    }

    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    pf = data["pricing"]
    bits = []
    if pf["updated"]:
        bits.append("价格表 " + pf["updated"])
    else:
        bits.append("价格表未标注日期")
    if pf["usdCnyDate"]:
        bits.append("汇率 %.2f（%s）" % (pf["usdCny"], pf["usdCnyDate"]))
    pricing_note = " · ".join(bits)
    html = (TEMPLATE.replace("__DATA__", payload)
                    .replace("__STAMP__", data["generatedAt"])
                    .replace("__PRICING__", pricing_note)
                    .replace("__PRICEWARN__", unpriced_badge(pf))
                    .replace("__FAVICON__", favicon_uri()))

    # 输出目录可能还不存在（WBTD_OUT 指到新目录时），先建出来再写
    try:
        os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
    except Exception:
        pass
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(html)

    rate = 100.0 * totals["hit"] / totals["prompt"] if totals["prompt"] else 0
    print("已生成: " + OUT)
    print("会话 %d 个 / 调用 %d 次 / prompt %s / 命中率 %.2f%% / 积分 %.2f / API 约 %.2f 元" % (
        len(sessions), totals["calls"], f"{totals['prompt']:,}", rate,
        totals["credit"], totals["cost"]))

    # 自检结果也打到终端，方便不开浏览器时发现漏读
    au = data["audit"]
    for r in au["roots"]:
        print("  扫描根 %-8s %s  (%d 个文件)" % (
            "✓" if r["exists"] else "✗", r["path"], r["files"]))
    if au["orphans"]:
        print("  ⚠ 发现 %d 个会话日志未被统计：" % len(au["orphans"]))
        for p in au["orphans"]:
            print("      " + p)
        print("    移到 archive/<批次名>/<原文件名>.jsonl 即可纳入")
    if au["duplicates"]:
        print("  ⚠ %d 个会话存在多份副本（已去重，取实时目录那份）：" % len(au["duplicates"]))
        for d in au["duplicates"]:
            print("      %s  %d 份" % (d["sid"][:8], len(d["paths"])))
    db = au.get("db")
    if db is None:
        print("  数据库校验 —  未找到 workbuddy.db，已跳过")
    elif db["missing"]:
        print("  ⚠ 数据库里有 %d 个未删除的会话找不到日志：" % len(db["missing"]))
        for m in db["missing"]:
            print("      %s  %s  (%s)" % (m["id"][:8], m["title"] or "(无标题)", m["status"]))
    else:
        print("  数据库校验 ✓  %d 个会话 / 未删除 %d 个，日志齐全" % (db["total"], db["active"]))
    if reused:
        print("  解析缓存 ✓  %d 个会话没变化，直接复用上次结果（只重读 %d 个）"
              % (reused, max(len(files) - reused, 0)))
    if restored:
        print("  快照 ✓  从历史快照补回 %d 个会话（日志已不在），共记录 %d 个"
              % (restored, len(store_sessions)))
    elif not snap_saved:
        print("  ⚠ 快照没写成功，日志若被删历史统计会丢")
    if not au["orphans"] and not au["duplicates"] and not (db and db["missing"]):
        print("  自检 ✓ 无遗漏、无重复")
    return 0


TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>白饭账本 · Token 用量</title>
<link rel="icon" type="image/png" href="__FAVICON__">
<style>
  :root{
    --bg:#f6f7f9;
    --card:#ffffff;
    --line:#e4e7ec;
    --text:#1c2024;
    --sub:#6b7280;
    --accent:#2f6fb3;
    --hit:#2b8a6f;
    --miss:#e07a5f;
    --out:#8b7bb8;
  }
  *{box-sizing:border-box}
  body{
    margin:0;padding:28px 24px 56px;
    background:var(--bg);color:var(--text);
    font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;
    font-size:14px;line-height:1.6;
  }
  .wrap{max-width:1120px;margin:0 auto}
  header{display:flex;align-items:baseline;justify-content:space-between;flex-wrap:wrap;gap:8px;margin-bottom:22px}
  h1{font-size:20px;font-weight:650;margin:0;letter-spacing:.2px}
  .stamp{color:var(--sub);font-size:12.5px}
  /* 未定价提示：从 .stamp 里独立出来，不受那行 opacity 影响，红得更明显 */
  .pn-warn{display:inline-block;margin-left:8px;font-size:11.5px;font-weight:600;
    color:#c0392b;background:#fdecea;border:1px solid #f3c4bf;border-radius:20px;
    padding:1px 8px;cursor:help;vertical-align:middle;line-height:1.7}
  .pn-warn:hover{background:#fbdcd8;border-color:#e9a9a2}
  .toolbar{display:flex;align-items:center;gap:12px;margin-bottom:14px;flex-wrap:wrap}
  .seg{display:inline-flex;background:#eef1f4;border-radius:8px;padding:2px;gap:2px}
  .seg button{border:0;background:transparent;padding:5px 12px;font-size:12.5px;color:#5b6470;
    border-radius:6px;cursor:pointer;font-family:inherit;transition:color .12s}
  .seg button:hover{color:#2b3440}
  .seg button.on{background:#fff;color:#1f2a33;font-weight:600;box-shadow:0 1px 2px rgba(0,0,0,.08)}
  .rangehint{font-size:12px;color:#9aa2ad}
  .tb-div{width:1px;height:18px;background:var(--line);margin:0 2px}
  /* 自定义日期区间 */
  .daterange{display:inline-flex;align-items:center;gap:6px}
  .daterange[hidden]{display:none}
  .daterange input{
    border:1px solid var(--line);background:var(--card);color:var(--text);
    border-radius:7px;padding:4px 8px;font-size:12.5px;font-family:inherit;
    font-variant-numeric:tabular-nums;
  }
  .daterange input:focus{outline:none;border-color:var(--accent)}
  .daterange .tilde{color:var(--sub);font-size:12px;user-select:none}
  .kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(168px,1fr));gap:12px;margin-bottom:26px}
  /* 只看 DSH 时只有 4 张卡：宽屏排满一行，窄屏再退回 2×2（断点见底部媒体查询） */
  .kpis.four{grid-template-columns:repeat(4,minmax(0,1fr))}
  .kpi{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px 18px}
  .kpi .lab{color:var(--sub);font-size:12.5px;margin-bottom:6px}
  .kpi .val{font-size:24px;font-weight:650;letter-spacing:-.2px;font-variant-numeric:tabular-nums}
  .kpi .val small{font-size:13px;font-weight:500;color:var(--sub);margin-left:3px}
  .kpi .note{color:var(--sub);font-size:12px;margin-top:4px}
  section{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px 20px 14px;margin-bottom:22px}
  h2{font-size:14.5px;font-weight:600;margin:0 0 4px}
  .hint{color:var(--sub);font-size:12.5px;margin:0 0 14px}
  .legend{display:flex;gap:16px;flex-wrap:wrap;font-size:12.5px;color:var(--sub);margin-bottom:8px}
  .legend i{display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:5px;vertical-align:middle}
  table{width:100%;border-collapse:collapse;font-size:13px;font-variant-numeric:tabular-nums}
  th{text-align:right;font-weight:500;color:var(--sub);font-size:12px;padding:7px 10px;border-bottom:1px solid var(--line);white-space:nowrap;cursor:pointer;user-select:none;vertical-align:bottom}
  th:first-child,td:first-child{text-align:left}
  th.l,td.l{text-align:left}
  th:hover{color:var(--accent)}
  /* 右对齐列：箭头放左侧，不挤动文字的右边界 */
  th.asc::before{content:"↑ ";color:var(--accent)}
  th.desc::before{content:"↓ ";color:var(--accent)}
  /* 左对齐列：箭头放右侧，同理 */
  th.l.asc::before,th.l.desc::before{content:none}
  th.l.asc::after{content:" ↑";color:var(--accent)}
  th.l.desc::after{content:" ↓";color:var(--accent)}
  td{padding:8px 10px;border-bottom:1px solid #f0f2f5;text-align:right;white-space:nowrap}
  td.l{padding-right:6px}
  /* 固定布局：表头与单元格同宽，右边界严格对齐 */
  table.fixed{table-layout:fixed}
  table.fixed th,table.fixed td{overflow:hidden;text-overflow:ellipsis}
  /* 来源：左侧色条 + 行底色，绿=WorkBuddy，蓝=DSH */
  td.src-wb{box-shadow:inset 3px 0 0 #2b8a6f}
  td.src-dsh{box-shadow:inset 3px 0 0 #2f6fb3}
  /* 会话表分页 */
  .pager{display:flex;align-items:center;gap:14px;flex-wrap:wrap;
    margin:0 0 10px;font-size:12.5px;color:var(--sub)}
  .pager.bottom{margin:14px 0 0;padding-top:12px;border-top:1px solid #f0f2f5}
  .pager select{border:1px solid var(--line);background:var(--card);color:var(--text);
    border-radius:6px;padding:3px 6px;font-size:12.5px;font-family:inherit}
  .pager button{border:1px solid var(--line);background:var(--card);color:var(--text);
    border-radius:6px;padding:4px 10px;font-size:12.5px;font-family:inherit;cursor:pointer}
  .pager button:hover:not(:disabled){border-color:var(--accent);color:var(--accent)}
  .pager button:disabled{opacity:.38;cursor:default}
  .pager b{color:var(--text);font-weight:600}
  .pg-nav{display:inline-flex;align-items:center;gap:8px}
  .cell{display:block;max-width:210px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  /* 会话标题两行：标题 + 项目·id */
  .t1{font-weight:600;color:var(--text);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .t2{font-size:11.5px;color:#9aa2ad;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;margin-top:1px}
  /* 命中率表头居中对齐整列（进度条 + 百分比），箭头不参与排版 */
  th.ctr{text-align:center;position:relative}
  th.ctr.asc::before{content:"↑";position:absolute;left:4px;color:var(--accent)}
  th.ctr.desc::before{content:"↓";position:absolute;left:4px;color:var(--accent)}
  tr.row{cursor:pointer}
  tr.row:hover td{background:#fafbfc}
  /* 来源底色：必须写在 hover 之后，悬停时保持同色系，不退回中性灰 */
  tr.row-wb td,tr.mrow-wb td{background:#fafdfb}
  tr.row-dsh td,tr.mrow-dsh td{background:#f9fcfe}
  tr.row-wb:hover td{background:#f3fbf6}
  tr.row-dsh:hover td{background:#f2faff}
  /* 命中率：小圆环 + 百分比，由单元格 text-align 居中，表头随之对齐 */
  td.ctr{text-align:center}
  .rate{display:inline-flex;align-items:center;gap:6px;vertical-align:middle}
  .rate b{font-weight:550;min-width:42px;text-align:right;font-variant-numeric:tabular-nums}
  .ring{width:17px;height:17px;flex:0 0 17px;display:block}
  /* 积分：数值 + 条（并排，条自适应剩余宽度） */
  .credrow{display:flex;align-items:center;gap:8px;justify-content:flex-end}
  .credrow b{font-weight:600;color:#2f6fb3;min-width:46px;text-align:right;font-variant-numeric:tabular-nums}
  .cbar{flex:1 1 auto;min-width:22px;height:5px;background:#e9eef6;border-radius:3px;overflow:hidden}
  .cbar span{display:block;height:100%;background:#2f6fb3;border-radius:3px;opacity:.9}
  /* API 消费用蓝色系，和积分区分 */
  .cbar.api{background:#f9eae7}
  .cbar.api span{background:#c0504d}
  .credrow b.api{color:#c0504d;min-width:44px}
  .mono{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:12.2px}
  .pill{display:inline-block;padding:1px 7px;border-radius:20px;background:#eef2f7;color:#4a5561;font-size:11.5px;margin-left:6px}
  .tag{display:inline-block;padding:1px 7px;border-radius:20px;font-size:11px;font-weight:500;line-height:1.65}
  .tg-c{background:#e7eef8;color:#2f6fb3}
  .tg-d{background:#f9e9e6;color:#c0504d}
  .tg-f{background:#eef1f4;color:#78818c}
  .dash{color:#c3c9d1}
  /* 来源小标签：挂在模型名后面，比单开一列省地方 */
  .src-tag{display:inline-block;margin-left:5px;padding:0 4px;border-radius:3px;
    font-size:10px;font-style:normal;line-height:15px;vertical-align:1px;letter-spacing:.2px}
  .t-wb{color:#2b8a6f;background:#eef7f3;border:1px solid #d5eae1}
  .t-dsh{color:#2f6fb3;background:#eef3fa;border:1px solid #d6e2f1}
  /* 模型性价比：两种单位不能直接比，用颜色归类 */
  .eff-credit{color:#2f6fb3}
  .eff-cash{color:#c0504d}
  .eff-free{color:#7a828d}
  td .eff-credit,td .eff-cash,td .eff-free{font-variant-numeric:tabular-nums}
  .zero{color:#c3c9d1;font-weight:500}
  .snapchip{display:inline-block;padding:0 5px;border-radius:3px;background:var(--bg3,#f1f3f6);
            color:#6b7280;font-size:10.5px;line-height:15px;vertical-align:1px;cursor:help}
  th small{font-size:10px;font-weight:400;color:#a3aab4;margin-left:1px}
  .detail td{background:#fbfcfd;padding:14px 10px 18px}
  .roundwrap{position:relative}
  .dlab{color:var(--sub);font-size:12px;margin-bottom:6px;display:flex;gap:14px;flex-wrap:wrap}
  .foot{color:var(--sub);font-size:12.5px;line-height:1.75}
  .foot code{background:#eef1f4;padding:1px 5px;border-radius:4px;font-size:12px}
  .empty{color:var(--sub);padding:12px 0}
  /* 数据自检 */
  .audit{width:100%;border-collapse:collapse;font-size:12.5px;margin-bottom:6px}
  .audit th{text-align:left;color:var(--sub);font-weight:500;padding:6px 8px;border-bottom:1px solid var(--line)}
  .audit td{padding:7px 8px;border-bottom:1px solid #f0f2f5;vertical-align:top}
  .audit code{background:#eef1f4;padding:1px 5px;border-radius:4px;font-size:11.5px;word-break:break-all}
  .ok{color:var(--hit)}
  .bad{color:#c0504d}
  .audit-alert{font-size:12.5px;font-weight:600;color:#c0504d;margin:12px 0 6px}
  .audit-list{margin:0 0 8px;padding-left:20px;font-size:12px;color:var(--text)}
  .audit-list li{margin-bottom:6px;line-height:1.6}
  .audit-list code{background:#eef1f4;padding:1px 5px;border-radius:4px;font-size:11.5px;word-break:break-all}
  .audit-sub{color:var(--sub);font-size:11.5px}
  .audit-tip{font-size:12px;color:var(--sub);line-height:1.7;margin-top:4px}
  .audit-db{font-size:12.5px;color:var(--sub);margin:12px 0 4px;padding-top:10px;border-top:1px solid #f0f2f5}
  @media (max-width:900px){
    th,td{padding:7px 6px}
  }
  @media (max-width:640px){
    .kpis{grid-template-columns:repeat(2,1fr)}
    th,td{padding:6px 5px;font-size:12px}
  }
  /* 4 张卡时，宽度不够排一行就退成 2×2；这条放在 640 断点之后才生效 */
  @media (max-width:700px){
    .kpis.four{grid-template-columns:repeat(2,minmax(0,1fr))}
  }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>白饭账本</h1>
    <div class="stamp">谁在吃白饭 · 数据快照 __STAMP__ · 本地会话日志统计<span id="arcHint"></span><br>
      <span style="font-size:11.5px;opacity:.75">重新运行本工具即可更新快照 · __PRICING__</span>__PRICEWARN__</div>
  </header>

  <div class="toolbar">
    <div class="seg" id="srcSeg"></div>
    <span class="tb-div"></span>
    <div class="seg" id="rangeSeg">
      <button data-r="7">近 7 天</button>
      <button data-r="30">近 30 天</button>
      <button data-r="month" class="on">本月</button>
      <button data-r="last">上月</button>
      <button data-r="all">全部</button>
      <button data-r="custom">自定义</button>
    </div>
    <span class="daterange" id="dateRange" hidden>
      <input type="date" id="dateFrom" aria-label="起始日期">
      <span class="tilde">~</span>
      <input type="date" id="dateTo" aria-label="结束日期">
    </span>
    <span class="rangehint" id="rangeHint"></span>
  </div>
  <div class="kpis" id="kpis"></div>

  <section>
    <h2>token 消耗和缓存命中率</h2>
    <div class="legend">
      <span><i style="background:#2b8a6f"></i>命中缓存</span>
      <span><i style="background:#e07a5f"></i>未命中</span>
      <span><i style="background:#2f6fb3"></i>命中率</span>
    </div>
    <div id="dayChart"></div>
  </section>

  <section id="creditSection">
    <h2>每日积分消耗</h2>
    <p class="hint">折线越低，读同样多的内容花得越少。</p>
    <div class="legend">
      <span><i style="background:#2f6fb3"></i>积分消耗</span>
      <span><i style="background:#7fa7cf"></i>每百万 token 积分</span>
    </div>
    <div id="creditChart"></div>
  </section>

  <section>
    <h2>每日直连消费</h2>
    <p class="hint">只统计走「直连」的模型；走积分抵扣的不产生这笔费用。订阅套餐或赠送额度下，这是等价价值，不是账单。</p>
    <div class="legend">
      <span><i style="background:#c0504d"></i>直连实付</span>
      <span><i style="background:#e39b96"></i>每百万 input 花费</span>
    </div>
    <div id="apiChart"></div>
  </section>

  <section id="modelSection">
    <h2>按模型</h2>
    <p class="hint">同一模型被两个工具用过时会拆成两行，模型名后面的 <i class="src-tag t-wb">WB</i> / <i class="src-tag t-dsh">DSH</i> 就是来源，左侧色条与行底色同步（绿=WorkBuddy，蓝=DSH）。<br>
      <b>模型性价比</b>把「每百万 input 花多少」倒过来，越大越划算：<b class="eff-credit">蓝色</b>是积分模型（M/千积分），<b class="eff-cash">红色</b>是直连模型（M/元）。两种币不能直接比大小。</p>
    <div id="modelList"></div>
  </section>

  <section id="sessSection">
    <h2>会话明细</h2>
    <p class="hint">点击任意一行查看该会话逐轮命中率曲线。表头可排序。左侧绿条绿底是 WorkBuddy，蓝条蓝底是 DSH。</p>
    <div id="sessTable"></div>
  </section>

  <section id="auditSection">
    <h2>数据自检</h2>
    <p class="hint">确认统计范围覆盖了所有能找到的会话日志。数字比预期少时，先看这里。</p>
    <div id="auditBox"></div>
  </section>

  <section>
    <h2>怎么读这些数</h2>
    <div class="foot">
      <p><b>命中率</b> = 命中缓存的 input token ÷ input token 总量。命中部分通常按更低单价计费，也可能更快，所以这个数越高越省。</p>
      <p><b>首轮天然偏低</b>：新开会话时上下文要首次写入缓存，这一轮几乎全算未命中。第 2 轮起复用前文，命中率会跳到 90% 以上。所以不要用单轮数据判断优劣。</p>
      <p><b>拉低命中率的常见原因</b>：频繁新开会话；在会话里改动系统提示或大段文件内容导致前缀失效；两次提问间隔太久，缓存已过期；每轮都塞入大量新文件。 </p>
      <p><b>积分性价比线</b>：把当前区间内「API 等价成本」除以「积分消耗」，得到每千积分等价多少钱。这个数通常在 30 元/千积分上下，和套餐实际售价接近——买套餐的单价低于它才划算，高于它不如直接调 API。注意它<b>不是你的账单</b>：WorkBuddy 是套餐订阅制，积分是买套餐拿到的，真正的支出是套餐费。</p>
      <p><b>两层计费，别混</b>：<br>
      ① <b>WorkBuddy 怎么扣你</b>：<span class="tag tg-c">积分</span> 走 WorkBuddy 套餐，扣 <b>WorkBuddy 积分</b>，不产生现金支出；<span class="tag tg-d">直连</span> 用你自己的 API Key 按 token 实付，<b>不扣 WorkBuddy 积分</b>（日志里 credit 为 0）；<span class="tag tg-f">免费</span> 是平台免费额度。<br>
      ② <b>厂商怎么收钱</b>：按量付费（元/百万 token，记在 <code>pricing.toml</code>，能算金额）；厂商订阅（包月，如 CodingPlan，折算不出单价）；厂商积分（各家自己的体系，汇率各不相同）。后两类本工具<b>不统计</b>。<br>
      <b>「积分」在本页面只指 WorkBuddy 积分</b>，别把 <code>credit_price_cny = 0.05</code> 当成厂商积分的汇率，也别当成你买积分的实际成本——那是抵扣价。腾讯云 Token Plan 的积分是另一套体系，两者基础定价相近但互不相通。</p>
      <p><b>积分怎么来的</b>：本地日志里每条模型回复都带一个 <code>credit</code> 字段，这里把它逐条累加，所以能拆到天、到会话、到模型。因计费规则可能调整，<b>官方数字以 WorkBuddy 官网为准</b>：应用内点左下角头像 → 设置 → 套餐与积分；或到官网右上角头像 → 个人中心 → 套餐与用量 → 积分消耗明细。</p>
      <p><b>积分和命中率的关系</b>：命中缓存的 token 单价低，未命中的按全价。所以「每百万 token 积分」这条线往上走，通常意味着那段时间新开会话多、或每轮灌入了大量新内容。</p>
      <p style="margin-top:10px">数据来自 <code>~/.workbuddy/projects/&lt;项目&gt;/&lt;会话&gt;.jsonl</code> 中每条回复的 usage 字段；已归档的会话会从 <code>archive/</code> 目录一并读取（同一会话只计一次，不重复累加）。本机装了 DeepSeekHarness 的话，它的会话缓存 <code>~/.dsh/storages/session_projcache/sessions/*.json</code> 也会并入，明细里是蓝条蓝底那一行，按直连计费；DSH 只有会话级累计，没有逐轮数据。要更新快照，重跑 <code>build_dashboard.py</code>（或双击 <code>launch.bat</code>）。</p>
    </div>
  </section>
</div>

<script id="data" type="application/json">__DATA__</script>
<script>
const D = JSON.parse(document.getElementById('data').textContent);

// token 一律以 M 为单位，避免 K/M/B 混用
const fmt = n => {
  const v = n / 1e6;
  if (v === 0) return '0M';
  if (v >= 0.01) return v.toFixed(2) + 'M';
  return v.toFixed(3) + 'M';
};
const pct = (h,t) => t ? (100*h/t).toFixed(2) + '%' : '—';
const esc = s => String(s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const tsFmt = ts => {
  if (!ts) return '—';
  const d = new Date(ts);
  const p = n => String(n).padStart(2,'0');
  return `${d.getFullYear()}-${p(d.getMonth()+1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
};
// 表格里用短格式，窄屏才放得下
const tsShort = ts => tsFmt(ts).slice(5);

// 命中率小圆环：r=7 周长 43.98
const ring = rate => {
  const C = 2 * Math.PI * 7;
  const v = Math.max(0, Math.min(100, rate));
  const off = C * (1 - v / 100);
  return '<svg class="ring" viewBox="0 0 20 20" aria-hidden="true">'
    + '<circle cx="10" cy="10" r="7" fill="none" stroke="#e8ebef" stroke-width="3"/>'
    + '<circle cx="10" cy="10" r="7" fill="none" stroke="#2b8a6f" stroke-width="3"'
    + ' stroke-dasharray="' + C.toFixed(2) + '" stroke-dashoffset="' + off.toFixed(2) + '"'
    + ' transform="rotate(-90 10 10)" stroke-linecap="round"/></svg>';
};

/* ---------- KPI ---------- */
function renderKpis(){
  const t = V.totals;
  const showCredit = t.showCredit !== false;   // 只看 DSH 时，积分相关卡片整块不出现
  const pc = t.promptCredit || t.prompt;   // 分母只算扣积分的模型
  const perM = pc ? t.credit / (pc / 1e6) : 0;
  // 平衡点：这批用量如果改走 API 要花多少 ÷ 实际消耗的积分
  const balance = t.credit > 0 ? t.costCredit / t.credit * 1000 : 0;
  // API 直连的 token 占比：反映多少活是花真钱干的，多少是花积分干的
  let tokAll = 0, tokApi = 0;
  (V.byModel || []).forEach(m => {
    const n = (m.prompt || 0) + (m.out || 0);
    tokAll += n;
    if (m.kind === 'direct') tokApi += n;
  });
  const apiTokPct = tokAll ? tokApi / tokAll * 100 : 0;

  const items = [];
  if (showCredit) {
    items.push({lab:'积分消耗', val:t.credit.toFixed(2), unit:'积分',
                note:`折合 API 价值 <b style="color:#2f6fb3">${(t.costCredit||0).toFixed(2)}</b> 元`,
                color:'#2f6fb3',
                title:'积分是折算出来的等价价值，不是真金白银。\n'
                     +'积分可能来自直接购买、套餐、活动赠送，实际成本各不相同。'});
  }
  items.push({lab:'直连花费', val:(t.costDirect||0).toFixed(2), unit:'元',
              note: showCredit ? `API token 占 ${apiTokPct.toFixed(1)}%`
                               : '全部走 API 按量付费',
              color:'#c0504d',
              title:'这是真金白银花掉的钱，按 API 刊例价计算。\n'
                   +'副标题的占比表示：多少 token 是走 API 付费跑的，其余走积分。'});
  if (showCredit) {
    items.push({lab:'积分性价比线', val: balance ? balance.toFixed(2) : '—',
                unit: balance ? '元/千积分' : '', note:'低于此价买积分更划算'});
  }
  // 缓存省下的钱 = 全部未命中要花的钱 - 实际花的钱
  const saved = Math.max(0, (t.costFull || 0) - (t.cost || 0));
  // 月消耗预测：按区间内实际有数据的天数平均，再放大到 30 天。
  // 用「有数据的天数」而不是日历跨度，避免月初几天被当成整月摊薄。
  const dates = (V.byDay || []).filter(d => d.calls > 0).map(d => d.d).sort();
  const spanDays = dates.length;
  const monCredit = spanDays ? t.credit / spanDays * 30 : 0;
  const monValue = spanDays ? (t.costCredit || 0) / spanDays * 30 : 0;
  const monDirect = spanDays ? (t.costDirect || 0) / spanDays * 30 : 0;

  items.push(
    // 每百万 input 花多少积分，直接受命中率影响：命中部分按缓存价扣，便宜得多
    {lab:'缓存命中率', val:pct(t.hit,t.prompt),
     note:`省下 <b style="color:#2b8a6f">${saved.toFixed(2)}</b> 元`
          + (showCredit ? ` · ${perM.toFixed(2)} 积分/百万` : ''),
     title:'柱顶那截红色就是未命中。\n'
          +'省下的钱 = 假设全部未命中要花的金额 − 实际花的金额。\n'
          +'「积分/百万」的分母是 input token，命中部分按缓存价扣，所以命中率越高这个数越低。'},
    {lab:'input token', val:fmt(t.prompt), note:`未命中 ${fmt(t.miss)} · output ${fmt(t.out)}`}
  );
  if (showCredit) {
    items.push({lab:'月消耗预测', val:Math.round(monCredit).toLocaleString(), unit:'积分/月',
                note:`≈ ${monValue.toFixed(0)} 元/月 · 按 ${spanDays} 天推算`,
                color:'#2f6fb3',
                title:'把当前区间的用量按「有数据的天数」平均，再放大到 30 天。\n'
                     +'区间太短（比如月初几天）时误差会比较大，只作参考。'});
  } else {
    items.push({lab:'月消耗预测', val:monDirect.toFixed(2), unit:'元/月',
                note:`按 ${spanDays} 天推算`, color:'#c0504d',
                title:'把当前区间的花费按「有数据的天数」平均，再放大到 30 天。'});
  }
  if (showCredit) {
    const idx = items.findIndex(i => i.lab === '积分性价比线');
    if (idx >= 0) items[idx].title =
      '每千积分能抵多少 API 用量，按各家刊例价折算。\n\n'
      + '怎么用：能以低于这个数的价格买到积分，就买积分；\n'
      + '买不到，不如直接给 API 充值。\n\n'
      + '实测通常在 30 元上下。官方名义的 50 元/千积分是「抵扣价」，\n'
      + '不等于你买积分的实际成本——套餐和活动会把单价压得更低。';
  }
  const kpis = document.getElementById('kpis');
  kpis.innerHTML = items.map(i => `
    <div class="kpi" ${i.title?`title="${i.title}"`:''}>
      <div class="lab">${i.lab}</div>
      <div class="val" ${i.color?`style="color:${i.color}"`:''}>${i.val}${i.unit?`<small>${i.unit}</small>`:''}</div>
      <div class="note">${i.note}</div>
    </div>`).join('');
  // 4 张卡（只看 DSH）时打上 four 标记：宽屏排一行，窄屏由媒体查询退回 2×2
  kpis.classList.toggle('four', items.length === 4);
}

/* ---------- 按天图 ---------- */
function drawTrend(){
  const days = V.byDay;
  const host = document.getElementById('dayChart');
  if (!days.length) { host.innerHTML = '<div class="empty">暂无数据</div>'; return; }

  const W = 1000, H = 320, pad = {l:78, r:58, t:20, b:46};
  const pw = W - pad.l - pad.r, ph = H - pad.t - pad.b;
  const maxTok = Math.max(...days.map(d => d.hit + d.miss), 1);
  const yL = v => pad.t + ph - (v / maxTok) * ph;
  const yR = p => pad.t + ph - (p / 100) * ph;
  const nDays = days.length;
  const step = pw / nDays;
  // 跨度大时降噪：日期标签抽稀、隐藏柱顶数值和折线圆点、柱子相接成色带
  const tickEvery = Math.max(1, Math.ceil(nDays / 10));
  const showVal = nDays <= 40;
  // 每个标签约占 34 个单位宽，天数多到放不下就隔几个画一个
  const valEvery = Math.max(1, Math.ceil(34 / step));
  const showDot = nDays <= 90;
  const bw = Math.min(step * (nDays > 180 ? 1 : 0.5), 64);
  const rx = bw < 3 ? 0 : 2;

  let s = `<svg viewBox="0 0 ${W} ${H}" width="100%" style="display:block;overflow:visible">`;

  // 横向网格（左轴）
  for (let i = 0; i <= 4; i++) {
    const v = maxTok * i / 4, y = yL(v);
    s += `<line x1="${pad.l}" x2="${W-pad.r}" y1="${y}" y2="${y}" stroke="#eef1f4" stroke-width="1"/>`;
    s += `<text x="${pad.l-10}" y="${y+4}" text-anchor="end" font-size="11" fill="#9aa2ad">${fmt(v)}</text>`;
  }
  // 右轴刻度
  for (let i = 0; i <= 4; i++) {
    const p = i * 25, y = yR(p);
    s += `<text x="${W-pad.r+10}" y="${y+4}" font-size="11" fill="#9aa2ad">${p}%</text>`;
  }

  const pts = [];
  days.forEach((d, i) => {
    const cx = pad.l + step * i + step / 2;
    const x = cx - bw / 2;
    if (i % tickEvery === 0) {
      s += `<text x="${cx}" y="${H-pad.b+20}" text-anchor="middle" font-size="11.5" fill="#6b7280">${d.d.slice(5)}</text>`;
    }
    if (!d.prompt) return;                       // 空白天不画柱也不连线
    const hh = (d.hit / maxTok) * ph;
    const mh = (d.miss / maxTok) * ph;
    const yTop = pad.t + ph - hh - mh;
    s += `<rect x="${x}" y="${yTop}" width="${bw}" height="${mh}" fill="#e07a5f" rx="${rx}"><title>${d.d} 未命中 ${d.miss.toLocaleString()}</title></rect>`;
    s += `<rect x="${x}" y="${pad.t+ph-hh}" width="${bw}" height="${hh}" fill="#2b8a6f" rx="${rx}"><title>${d.d} 命中 ${d.hit.toLocaleString()}</title></rect>`;
    pts.push([cx, yR(100 * d.hit / d.prompt), 100 * d.hit / d.prompt, d.d]);
  });

  // 命中率折线
  s += `<path d="${pts.map((p,i)=>(i?'L':'M')+p[0]+' '+p[1]).join(' ')}" fill="none" stroke="#2f6fb3" stroke-width="2" stroke-linejoin="round"/>`;
  pts.forEach((p, i) => {
    if (showDot) s += `<circle cx="${p[0]}" cy="${p[1]}" r="3.6" fill="#fff" stroke="#2f6fb3" stroke-width="2"><title>${p[3]} 命中率 ${p[2].toFixed(1)}%</title></circle>`;
    if (showVal && i % valEvery === 0) s += `<text x="${p[0]}" y="${p[1]-11}" text-anchor="middle" font-size="11" fill="#2f6fb3" font-weight="600">${p[2].toFixed(1)}%</text>`;
  });

  s += '</svg>';
  host.innerHTML = s;
}

/* ---------- 每日积分 ---------- */
function drawCredit(){
  const sec = document.getElementById('creditSection');
  if (V.totals.showCredit === false) {   // 只看 DSH：没有积分概念，整块收起
    sec.style.display = 'none';
    return;
  }
  sec.style.display = '';
  const days = V.byDay;
  const host = document.getElementById('creditChart');
  if (!days.length || !days.some(d => d.credit > 0)) {
    host.innerHTML = '<div class="empty">日志里没有积分字段</div>';
    return;
  }

  const W = 1000, H = 260, pad = {l:64, r:64, t:18, b:42};
  const pw = W - pad.l - pad.r, ph = H - pad.t - pad.b;
  const maxC = Math.max(...days.map(d => d.credit), 1);
  const perMs = days.map(d => d.prompt ? d.credit / (d.prompt / 1e6) : 0);
  const maxP = Math.max(...perMs, 0.1);
  const yL = v => pad.t + ph - (v / maxC) * ph;
  const yR = v => pad.t + ph - (v / maxP) * ph;
  const nDays = days.length;
  const step = pw / nDays;
  const tickEvery = Math.max(1, Math.ceil(nDays / 10));
  const showVal = nDays <= 40;
  // 每个标签约占 34 个单位宽，天数多到放不下就隔几个画一个
  const valEvery = Math.max(1, Math.ceil(34 / step));
  const showDot = nDays <= 90;
  const bw = Math.min(step * (nDays > 180 ? 1 : 0.5), 58);
  const rx = bw < 3 ? 0 : 2;

  let s = `<svg viewBox="0 0 ${W} ${H}" width="100%" style="display:block;overflow:visible">`;
  for (let i = 0; i <= 4; i++) {
    const v = maxC * i / 4, y = yL(v);
    s += `<line x1="${pad.l}" x2="${W-pad.r}" y1="${y}" y2="${y}" stroke="#eef1f4"/>`;
    s += `<text x="${pad.l-10}" y="${y+4}" text-anchor="end" font-size="11" fill="#9aa2ad">${v.toFixed(v<10?1:0)}</text>`;
    s += `<text x="${W-pad.r+10}" y="${y+4}" font-size="11" fill="#9aa2ad">${(maxP*i/4).toFixed(1)}</text>`;
  }

  const pts = [];
  days.forEach((d, i) => {
    const cx = pad.l + step * i + step / 2;
    if (i % tickEvery === 0) {
      s += `<text x="${cx}" y="${H-pad.b+20}" text-anchor="middle" font-size="11.5" fill="#6b7280">${d.d.slice(5)}</text>`;
    }
    if (!d.credit) return;
    const h = (d.credit / maxC) * ph;
    s += `<rect x="${cx-bw/2}" y="${pad.t+ph-h}" width="${bw}" height="${h}" fill="#2f6fb3" rx="${rx}" opacity="0.85"><title>${d.d} 消耗 ${d.credit.toFixed(2)} 积分</title></rect>`;
    if (showVal && i % valEvery === 0) s += `<text x="${cx}" y="${pad.t+ph-h-6}" text-anchor="middle" font-size="10.5" fill="#2f6fb3" font-weight="600">${d.credit.toFixed(0)}</text>`;
    const perM = d.prompt ? d.credit / (d.prompt / 1e6) : 0;
    pts.push([cx, yR(perM), perM, d.d]);
  });

  if (pts.length > 1) {
    s += `<path d="${pts.map((p,i)=>(i?'L':'M')+p[0]+' '+p[1]).join(' ')}" fill="none" stroke="#7fa7cf" stroke-width="2" stroke-linejoin="round" stroke-dasharray="5 4"/>`;
  }
  if (showDot) pts.forEach(p => {
    s += `<circle cx="${p[0]}" cy="${p[1]}" r="3.4" fill="#fff" stroke="#7fa7cf" stroke-width="2"><title>${p[3]} 每百万 token ${p[2].toFixed(2)} 积分</title></circle>`;
  });
  s += '</svg>';
  host.innerHTML = s;
}

/* ---------- 每日直连消费 ---------- */
function drawApiCost(){
  const days = V.byDay;
  const host = document.getElementById('apiChart');
  if (!days.length || !days.some(d => d.costDirect > 0)) {
    host.innerHTML = '<div class="empty">这段时间没有走直连计费的调用</div>';
    return;
  }

  const W = 1000, H = 260, pad = {l:64, r:64, t:18, b:42};
  const pw = W - pad.l - pad.r, ph = H - pad.t - pad.b;
  const maxC = Math.max(...days.map(d => d.costDirect), 0.01);
  const perMs = days.map(d => d.prompt ? d.costDirect / (d.prompt / 1e6) : 0);
  const maxP = Math.max(...perMs, 0.01);
  const yL = v => pad.t + ph - (v / maxC) * ph;
  const yR = v => pad.t + ph - (v / maxP) * ph;
  const nDays = days.length;
  const step = pw / nDays;
  const tickEvery = Math.max(1, Math.ceil(nDays / 10));
  const showVal = nDays <= 40;
  // 每个标签约占 34 个单位宽，天数多到放不下就隔几个画一个
  const valEvery = Math.max(1, Math.ceil(34 / step));
  const showDot = nDays <= 90;
  const bw = Math.min(step * (nDays > 180 ? 1 : 0.5), 58);
  const rx = bw < 3 ? 0 : 2;

  let s = `<svg viewBox="0 0 ${W} ${H}" width="100%" style="display:block;overflow:visible">`;
  for (let i = 0; i <= 4; i++) {
    const v = maxC * i / 4, y = yL(v);
    s += `<line x1="${pad.l}" x2="${W-pad.r}" y1="${y}" y2="${y}" stroke="#eef1f4"/>`;
    s += `<text x="${pad.l-10}" y="${y+4}" text-anchor="end" font-size="11" fill="#9aa2ad">${v.toFixed(v<10?1:0)}</text>`;
    s += `<text x="${W-pad.r+10}" y="${y+4}" font-size="11" fill="#9aa2ad">${(maxP*i/4).toFixed(2)}</text>`;
  }

  const pts = [];
  days.forEach((d, i) => {
    const cx = pad.l + step * i + step / 2;
    if (i % tickEvery === 0) {
      s += `<text x="${cx}" y="${H-pad.b+20}" text-anchor="middle" font-size="11.5" fill="#6b7280">${d.d.slice(5)}</text>`;
    }
    if (!d.costDirect) return;
    const h = (d.costDirect / maxC) * ph;
    s += `<rect x="${cx-bw/2}" y="${pad.t+ph-h}" width="${bw}" height="${h}" fill="#c0504d" rx="${rx}" opacity="0.85"><title>${d.d} 实付 ${d.costDirect.toFixed(2)} 元</title></rect>`;
    if (showVal && i % valEvery === 0) s += `<text x="${cx}" y="${pad.t+ph-h-6}" text-anchor="middle" font-size="10.5" fill="#c0504d" font-weight="600">${d.costDirect.toFixed(1)}</text>`;
    const perM = d.prompt ? d.costDirect / (d.prompt / 1e6) : 0;
    pts.push([cx, yR(perM), perM, d.d]);
  });

  if (pts.length > 1) {
    s += `<path d="${pts.map((p,i)=>(i?'L':'M')+p[0]+' '+p[1]).join(' ')}" fill="none" stroke="#e39b96" stroke-width="2" stroke-linejoin="round" stroke-dasharray="5 4"/>`;
  }
  if (showDot) pts.forEach(p => {
    s += `<circle cx="${p[0]}" cy="${p[1]}" r="3.4" fill="#fff" stroke="#e39b96" stroke-width="2"><title>${p[3]} 每百万 input ${p[2].toFixed(3)} 元</title></circle>`;
  });
  s += '</svg>';
  host.innerHTML = s;
}

const kindTag = k => k === 'credit' ? '<span class="tag tg-c">积分</span>'
  : k === 'free' ? '<span class="tag tg-f">免费</span>'
  : '<span class="tag tg-d">直连</span>';

// 来源色条：绿=WorkBuddy，蓝=DSH
const srcCls = s => s === 'dsh' ? 'src-dsh' : 'src-wb';

/* ---------- 按模型 ---------- */
function drawModels(){
  const ms = V.byModel;
  const host = document.getElementById('modelList');
  if (!ms.length) { host.innerHTML = '<div class="empty">暂无数据</div>'; return; }
  // 每个模型名只会落在一种计费方式下，故积分与金额合并成一列：
  // 积分模型按积分归一，直连模型按成本归一
  const maxCredit = Math.max(...ms.filter(x => x.kind === 'credit').map(x => x.credit), 1);
  const maxCostD = Math.max(...ms.filter(x => x.kind === 'direct').map(x => x.cost), 0.01);
  host.innerHTML = '<table class="fixed"><colgroup>' +
    '<col style="width:29%"><col style="width:7%"><col style="width:7%">' +
    '<col style="width:11%"><col style="width:13%"><col style="width:17%"><col style="width:16%">' +
    '</colgroup><thead><tr><th class="l">模型</th><th class="ctr">计费</th>' +
    '<th>调用</th><th>input</th><th class="ctr">命中率</th>' +
    '<th class="ctr">积分 / API<small>(元)</small></th>' +
    '<th class="ctr" title="把「每百万 input 花多少」倒过来，越大越划算。&#10;积分模型：1000 积分能跑多少百万 input（M/千积分）&#10;直连模型：1 元能跑多少百万 input（M/元）&#10;两种币单位不同，数字不能直接比大小，所以按颜色区分：蓝=积分，红=现金。&#10;样本很小时（1 次调用）这个数波动很大，看左边总额更准。"' +
    ' style="cursor:help">模型性价比<small>积分 / 现金</small></th></tr></thead><tbody>' +
    ms.map(m => {
      const r = m.prompt ? 100 * m.hit / m.prompt : 0;
      const isC = m.kind === 'credit';
      // 性价比：把「每百万 input 花多少」倒过来，数字越大越划算。
      // 积分模型用「千积分能跑多少 M」，现金模型用「1 元能跑多少 M」——
      // 两种币不能混算，所以单位写在格子里。
      // 千积分 / 1 元能跑多少 M input。分母是「每 M 花多少」，别漏了 prompt。
      const perM = m.prompt
        ? (isC ? 1000 * (m.prompt / 1e6) / (m.credit || 1)
               : (m.prompt / 1e6) / (m.cost || 1))
        : 0;
      const perUnit = isC ? 'M/千积分' : 'M/元';
      // 单位不同所以按颜色归类：蓝=积分，红=现金；免费另算
      const effCls = m.kind === 'free' ? 'eff-free' : (isC ? 'eff-credit' : 'eff-cash');
      let eff = '<span class="dash">—</span>';
      if (m.prompt && (isC ? m.credit > 0 : m.cost > 0)) {
        eff = `<b class="${effCls}">${perM.toFixed(1)}</b> <small>${perUnit}</small>`;
      } else if (m.kind === 'free') {
        eff = '<span class="dash">免费</span>';
      }
      let cell = '<span class="dash">—</span>';
      if (isC) {
        const cw = Math.max(2, 100 * m.credit / maxCredit);
        cell = `<div class="credrow"><div class="cbar"><span style="width:${cw.toFixed(1)}%"></span></div><b>${m.credit.toFixed(2)}</b></div>`;
      } else if (m.kind === 'direct') {
        const aw = Math.max(2, 100 * m.cost / maxCostD);
        cell = `<div class="credrow"><div class="cbar api"><span style="width:${aw.toFixed(1)}%"></span></div><b class="api">${m.cost.toFixed(2)}</b></div>`;
      }
      const isDsh = m.src === 'dsh';
      const tag = `<i class="src-tag ${isDsh ? 't-dsh' : 't-wb'}" title="${isDsh ? '来自 DeepSeekHarness 的会话' : '来自 WorkBuddy 的会话'}">${isDsh ? 'DSH' : 'WB'}</i>`;
      return `<tr class="${isDsh ? 'mrow-dsh' : 'mrow-wb'}"><td class="l mono ${srcCls(m.src)}">${esc(m.model)} ${tag}</td>
        <td class="ctr">${kindTag(m.kind)}</td>
        <td>${m.calls.toLocaleString()}</td>
        <td>${fmt(m.prompt)}</td>
        <td class="ctr"><div class="rate">${ring(r)}<b>${r.toFixed(1)}%</b></div></td>
        <td>${cell}</td>
        <td class="ctr">${eff}</td></tr>`;
    }).join('') + '</tbody></table>';
}

/* ---------- 会话表 ---------- */
const SORTS = {
  start: (a,b) => a.start - b.start,
  end: (a,b) => a.end - b.end,
  project: (a,b) => a.title.localeCompare(b.title),
  calls: (a,b) => a.calls - b.calls,
  prompt: (a,b) => a.prompt - b.prompt,
  rate: (a,b) => (a.hit/a.prompt) - (b.hit/b.prompt),
  out: (a,b) => a.out - b.out,
  credit: (a,b) => a.credit - b.credit,
  cost: (a,b) => a.cost - b.cost
};
let sortKey = 'end', sortDir = -1, openId = null;   // 默认按最后对话倒序，最新在最上面
// 会话表分页：条数不多就全显示，多了才分页。PAGE_SIZE=0 表示不分页
const PAGE_THRESHOLD = 50;
let PAGE_SIZE = 50;
let PAGE = 1;

function roundChart(sess){
  const rs = sess.rounds;
  if (rs.length < 2) return '<div class="empty">该会话只有 1 轮，没有曲线可看。</div>';
  const W = 980, H = 190, pad = {l:44, r:20, t:14, b:28};
  const pw = W - pad.l - pad.r, ph = H - pad.t - pad.b;
  const x = i => pad.l + (rs.length === 1 ? pw/2 : pw * i / (rs.length - 1));
  const y = p => pad.t + ph - (p / 100) * ph;

  let s = `<svg viewBox="0 0 ${W} ${H}" width="100%" style="display:block">`;
  [0,25,50,75,100].forEach(p => {
    s += `<line x1="${pad.l}" x2="${W-pad.r}" y1="${y(p)}" y2="${y(p)}" stroke="#eef1f4"/>`;
    s += `<text x="${pad.l-8}" y="${y(p)+4}" text-anchor="end" font-size="10.5" fill="#9aa2ad">${p}%</text>`;
  });

  const data = rs.map((r, i) => {
    const tot = r[1] + r[2];
    return [x(i), y(tot ? 100 * r[1] / tot : 0), tot ? 100 * r[1] / tot : 0, tot];
  });

  // 面积
  const area = `M${data[0][0]},${pad.t+ph} ` + data.map(d => `L${d[0]},${d[1]}`).join(' ') + ` L${data[data.length-1][0]},${pad.t+ph} Z`;
  s += `<path d="${area}" fill="#2b8a6f" opacity="0.08"/>`;
  s += `<path d="${data.map((d,i)=>(i?'L':'M')+d[0]+' '+d[1]).join(' ')}" fill="none" stroke="#2b8a6f" stroke-width="1.8" stroke-linejoin="round"/>`;
  // 点：轮次多时抽稀，避免糊成一片
  const every = Math.max(1, Math.ceil(data.length / 60));
  data.forEach((d, i) => {
    if (i % every && i !== data.length - 1) return;
    s += `<circle cx="${d[0]}" cy="${d[1]}" r="2.6" fill="#fff" stroke="#2b8a6f" stroke-width="1.6"><title>第 ${i+1} 轮 · ${d[2].toFixed(1)}% · ${fmt(d[3])} tok</title></circle>`;
  });
  s += `<text x="${pad.l}" y="${H-8}" font-size="10.5" fill="#9aa2ad">第 1 轮</text>`;
  s += `<text x="${W-pad.r}" y="${H-8}" text-anchor="end" font-size="10.5" fill="#9aa2ad">第 ${rs.length} 轮</text>`;
  s += '</svg>';
  return s;
}

function renderTable(){
  const y0 = window.scrollY;
  const arr = V.sessions.slice().sort((a,b) => SORTS[sortKey](a,b) * sortDir);
  const arrow = k => k === sortKey ? (sortDir > 0 ? ' class="asc"' : ' class="desc"') : '';
  const maxCredit = Math.max(...V.sessions.map(x => x.credit), 1);
  const maxCost = Math.max(...V.sessions.map(x => x.cost), 0.01);

  // 条数少就全显示；多了才分页
  const total = arr.length;
  const paged = total > PAGE_THRESHOLD;
  const size = (!paged || PAGE_SIZE === 0) ? Math.max(total, 1) : PAGE_SIZE;
  const pages = Math.max(1, Math.ceil(total / size));
  PAGE = Math.min(Math.max(1, PAGE), pages);
  const start = (PAGE - 1) * size;
  const view = arr.slice(start, start + size);

  // 分页条在表格上下各一份，滚到底部也能翻页
  const pagerBar = bottom => {
    if (!paged) {
      // 不需要翻页：只在表格上方说明一次，底部不重复
      return bottom ? '' : `<div class="pager"><span>共 ${total} 个会话，已全部显示</span></div>`;
    }
    const opts = [20, 50, 100].map(n =>
      `<option value="${n}"${PAGE_SIZE === n ? ' selected' : ''}>${n}</option>`).join('')
      + `<option value="0"${PAGE_SIZE === 0 ? ' selected' : ''}>全部</option>`;
    return `<div class="pager${bottom ? ' bottom' : ''}">
      <span>共 ${total} 个会话，显示 ${start + 1}–${Math.min(start + size, total)}</span>
      <span>每页 <select class="pageSize">${opts}</select> 条</span>
      <span class="pg-nav">
        <button class="pgPrev"${PAGE <= 1 ? ' disabled' : ''}>上一页</button>
        <span>第 <b>${PAGE}</b> / ${pages} 页</span>
        <button class="pgNext"${PAGE >= pages ? ' disabled' : ''}>下一页</button>
      </span>
    </div>`;
  };

  // 只看 DSH 时没有积分列，列宽重新分配
  const showCredit = V.totals.showCredit !== false;
  const colgroup = showCredit
    ? `<col style="width:23%"><col style="width:10%"><col style="width:10%"><col style="width:6%">
       <col style="width:8%"><col style="width:10%"><col style="width:15%"><col style="width:11%"><col style="width:7%">`
    : `<col style="width:26%"><col style="width:11%"><col style="width:11%"><col style="width:7%">
       <col style="width:9%"><col style="width:11%"><col style="width:17%"><col style="width:8%">`;

  let html = pagerBar(false) + `<table class="fixed"><colgroup>${colgroup}
  </colgroup><thead><tr>
    <th class="l" data-k="project"${arrow('project')}>会话标题</th>
    <th class="l" data-k="start"${arrow('start')}>开始时间</th>
    <th class="l" data-k="end"${arrow('end')}>最后对话</th>
    <th data-k="calls"${arrow('calls')}>轮次</th>
    <th data-k="prompt"${arrow('prompt')}>input</th>
    <th data-k="rate"${arrow('rate')} class="ctr">命中率</th>
    ${showCredit ? `<th data-k="credit"${arrow('credit')} class="ctr">积分</th>` : ''}
    <th data-k="cost"${arrow('cost')} class="ctr" title="只统计直连计费的模型，按 pricing.toml 的 API 刊例价估算">API 消费<small>(元)</small></th>
    <th data-k="out"${arrow('out')}>output</th>
  </tr></thead><tbody>`;

  view.forEach(s => {
    const r = s.prompt ? 100 * s.hit / s.prompt : 0;
    html += `<tr class="row ${s.src === 'dsh' ? 'row-dsh' : 'row-wb'}" data-id="${s.id}">
      <td class="l ${srcCls(s.src)}"><div class="t1" title="${esc(s.title)}">${esc(s.title)}</div>
        <div class="t2">${esc(s.project)} · <span class="mono">${s.id}</span>${s.snap
          ? ' · <span class="snapchip" title="原始日志已不在，这些数字来自历史快照">快照</span>' : ''}</div></td>
      <td class="l" style="color:#6b7280" title="${tsFmt(s.start)}">${tsShort(s.start)}</td>
      <td class="l" style="color:#6b7280" title="${tsFmt(s.end)}">${tsShort(s.end)}</td>
      <td>${s.calls.toLocaleString()}</td>
      <td>${fmt(s.prompt)}</td>
      <td class="ctr"><div class="rate">${ring(r)}<b>${r.toFixed(1)}%</b></div></td>
      ${showCredit ? `<td class="ctr">${s.credit > 0
        ? `<div class="credrow"><div class="cbar"><span style="width:${Math.max(2, 100 * s.credit / maxCredit).toFixed(1)}%"></span></div><b>${s.credit.toFixed(2)}</b></div>`
        : '<span class="zero">0.00</span>'}</td>` : ''}
      <td>${s.cost > 0
        ? `<div class="credrow"><div class="cbar api"><span style="width:${Math.max(2, 100 * s.cost / maxCost).toFixed(1)}%"></span></div><b class="api">${s.cost.toFixed(2)}</b></div>`
        : '<span class="zero">0.00</span>'}</td>
      <td>${fmt(s.out)}</td>
    </tr>`;
    if (openId === s.id) {
      html += `<tr class="detail"><td colspan="${showCredit ? 9 : 8}">
        <div class="dlab"><span>逐轮命中率</span><span>时间 ${tsFmt(s.start)} → ${tsFmt(s.end)}</span>
          <span>命中 ${fmt(s.hit)} / 未命中 ${fmt(s.miss)}</span><span>output ${fmt(s.out)}</span>
          ${showCredit ? `<span style="color:#2f6fb3">积分 ${s.credit.toFixed(2)}</span>` : ''}
          <span style="color:#c0504d">API ${s.cost.toFixed(2)} 元</span></div>
        <div class="roundwrap">${roundChart(s)}</div>
      </td></tr>`;
    }
  });
  html += '</tbody></table>' + pagerBar(true);
  const host = document.getElementById('sessTable');
  host.innerHTML = html;

  host.querySelectorAll('th[data-k]').forEach(th => {
    th.onclick = () => {
      const k = th.dataset.k;
      if (k === sortKey) sortDir *= -1;
      else { sortKey = k; sortDir = (k === 'project' || k === 'start') ? 1 : -1; }
      PAGE = 1;                      // 换排序回到第一页
      renderTable();
    };
  });

  // 分页控件（上下两份，统一用 class 绑定）
  const toTop = () => {
    const sec = document.getElementById('sessSection');
    if (sec) sec.scrollIntoView({block: 'start'});
  };
  host.querySelectorAll('.pageSize').forEach(sel => {
    sel.onchange = () => { PAGE_SIZE = +sel.value; PAGE = 1; renderTable(); toTop(); };
  });
  host.querySelectorAll('.pgPrev').forEach(b => {
    b.onclick = () => { if (PAGE > 1) { PAGE--; renderTable(); toTop(); } };
  });
  host.querySelectorAll('.pgNext').forEach(b => {
    b.onclick = () => { if (PAGE < pages) { PAGE++; renderTable(); toTop(); } };
  });

  host.querySelectorAll('tr.row').forEach(tr => {
    tr.onclick = () => {
      openId = (openId === tr.dataset.id) ? null : tr.dataset.id;
      renderTable();
      const el = host.querySelector('tr.detail');
      if (el) {
        const r = el.getBoundingClientRect();
        if (r.top < 0 || r.top > window.innerHeight - 120) {
          el.scrollIntoView({block: 'nearest'});
        }
      }
    };
  });
  window.scrollTo(0, y0);   // 重建 DOM 会丢滚动位置，这里还原
}

/* ---------- 时间范围筛选 ---------- */
const pad2 = n => String(n).padStart(2, '0');
const dstr = dt => `${dt.getFullYear()}-${pad2(dt.getMonth() + 1)}-${pad2(dt.getDate())}`;
let RANGE = 'month';          // 默认本月
// 只装了一个软件就没有「全部」的意义，直接锁定到那一个
const SRC_AVAIL = (D.sources && D.sources.length) ? D.sources : ['wb', 'dsh'];
let SRC = SRC_AVAIL.length === 1 ? SRC_AVAIL[0] : 'all';
let CUSTOM = {from: '', to: ''};   // 自定义区间，空值表示该端不限制
let V = null;                 // 当前视图下的聚合结果

function windowRange(){
  const all = D.byDay.map(x => x.d);
  if (!all.length) return {from: '', to: ''};
  if (RANGE === 'custom') {
    return {from: CUSTOM.from || all[0], to: CUSTOM.to || all[all.length - 1]};
  }
  if (RANGE === 'all') return {from: all[0], to: all[all.length - 1]};
  const today = new Date();
  if (RANGE === 'month') {
    return {from: `${today.getFullYear()}-${pad2(today.getMonth() + 1)}-01`, to: dstr(today)};
  }
  if (RANGE === 'last') {           // 上一个自然月整月
    const from = new Date(today.getFullYear(), today.getMonth() - 1, 1);
    const to = new Date(today.getFullYear(), today.getMonth(), 0);   // 上月末
    return {from: dstr(from), to: dstr(to)};
  }
  const n = +RANGE;           // 7 / 30
  const from = new Date(today.getFullYear(), today.getMonth(), today.getDate() - (n - 1));
  return {from: dstr(from), to: dstr(today)};
}

function computeView(){
  const w = windowRange();
  const inR = d => d >= w.from && d <= w.to;
  const showCredit = SRC !== 'dsh';        // DSH 不产生积分，只看 DSH 时积分相关内容整块隐藏

  // 模型级计费属性（不随区间变），会话/模型重算都要用
  const kindOf = {};
  (D.byModel || []).forEach(x => { kindOf[x.model] = x.kind; });

  // 按天骨架：沿用预生成的连续日期，保证区间内没有数据的日子也在 X 轴上
  const dayMap = {};
  D.byDay.filter(x => inR(x.d)).forEach(x => {
    dayMap[x.d] = {d: x.d, prompt: 0, hit: 0, miss: 0, out: 0, credit: 0,
                   cost: 0, costFull: 0, costDirect: 0, promptCredit: 0, calls: 0};
  });

  const mm = {};                            // 模型 × 天
  const sessions = [];
  D.sessions.forEach(s => {
    const src = s.src === 'dsh' ? 'dsh' : 'wb';
    if (SRC !== 'all' && SRC !== src) return;
    const rs = s.rounds.filter(r => inR(r[6]));
    if (!rs.length) return;
    let hit = 0, miss = 0, out = 0, credit = 0, costDirect = 0;
    rs.forEach(r => {
      // kind 必须按来源判：同一个模型名可能两边都用过（WorkBuddy 扣积分、DSH 直接付钱）。
      // 只看模型名会把 DSH 那部分钱算进积分里，直连花费就少了。
      const kind = (src === 'dsh' ? 'direct' : (kindOf[r[7]] || 'credit'));
      const cost = r[5];
      hit += r[1]; miss += r[2]; out += r[3]; credit += r[4];
      if (kind === 'direct') costDirect += cost;

      const o = dayMap[r[6]];
      if (o) {
        o.hit += r[1]; o.miss += r[2]; o.prompt += r[1] + r[2];
        o.out += r[3]; o.credit += r[4]; o.cost += cost; o.calls += 1;
        // r[8] 是「全部未命中」的成本，和实际成本的差值就是缓存省下的钱
        o.costFull += (r[8] || cost);
        if (kind === 'direct') o.costDirect += cost;
        if (kind === 'credit') o.promptCredit += r[1] + r[2];
      }
      const key = r[7] + '\u0000' + src + '\u0000' + r[6];
      const md = mm[key] || (mm[key] = {m: r[7], src: src, d: r[6], calls: 0, hit: 0,
                                        miss: 0, out: 0, credit: 0, cost: 0});
      md.calls += 1; md.hit += r[1]; md.miss += r[2];
      md.out += r[3]; md.credit += r[4]; md.cost += cost;
    });
    sessions.push({
      id: s.id, title: s.title, project: s.project, src: src, snap: !!s.snap,
      start: rs[0][0], end: rs[rs.length - 1][0], rounds: rs,
      calls: rs.length, hit: hit, miss: miss, out: out,
      prompt: hit + miss,
      credit: Math.round(credit * 100) / 100,
      cost: costDirect
    });
  });

  const byDay = Object.keys(dayMap).sort().map(k => dayMap[k]);

  // 按模型：把 模型×来源×天 汇总回「模型 × 来源」
  const byModelMap = {};
  Object.keys(mm).forEach(k => {
    const x = mm[k];
    const bk = x.m + '\u0000' + x.src;
    const o = byModelMap[bk] || (byModelMap[bk] = {model: x.m, src: x.src, calls: 0,
                                                   hit: 0, miss: 0, out: 0, credit: 0, cost: 0});
    o.calls += x.calls; o.hit += x.hit; o.miss += x.miss;
    o.out += x.out; o.credit += x.credit; o.cost += x.cost;
  });
  const byModel = Object.keys(byModelMap).map(k => {
    const o = byModelMap[k];
    const kd = o.src === 'dsh' ? 'direct' : (kindOf[o.model] || 'credit');
    return {model: o.model, src: o.src, calls: o.calls, hit: o.hit, miss: o.miss,
            out: o.out, prompt: o.hit + o.miss, credit: o.credit, cost: o.cost, kind: kd};
  }).sort((a, b) => b.prompt - a.prompt);

  const totals = {calls: 0, hit: 0, miss: 0, out: 0, credit: 0, cost: 0,
                  costFull: 0, costDirect: 0, promptCredit: 0};
  byDay.forEach(d => {
    totals.calls += d.calls; totals.hit += d.hit; totals.miss += d.miss;
    totals.out += d.out; totals.credit += d.credit;
    totals.cost += d.cost; totals.costFull += d.costFull;
    totals.costDirect += (d.costDirect || 0);
    totals.promptCredit += (d.promptCredit || 0);
  });
  totals.costCredit = Math.max(0, totals.cost - totals.costDirect);
  totals.prompt = totals.hit + totals.miss;
  totals.sessions = sessions.length;
  totals.showCredit = showCredit;

  V = {totals: totals, byDay: byDay, byModel: byModel, sessions: sessions};
}

/* ---------- 数据自检 ---------- */
function renderAudit(){
  const a = D.audit, box = document.getElementById('auditBox');
  if (!box) return;
  if (!a) { box.innerHTML = '<div class="empty">无自检数据</div>'; return; }

  let h = '<table class="audit"><thead><tr><th>扫描根</th><th>状态</th><th style="text-align:right">文件数</th></tr></thead><tbody>';
  a.roots.forEach(r => {
    h += '<tr><td><code>' + esc(r.path) + '</code>'
       + (r.archive ? ' <span class="tag tg-c">归档</span>' : '') + '</td>'
       + '<td>' + (r.exists ? '<span class="ok">✓ 可读</span>' : '<span class="bad">✗ 不存在</span>') + '</td>'
       + '<td style="text-align:right">' + r.files + '</td></tr>';
  });
  h += '</tbody></table>';

  const db = a.db;
  if (db) {
    h += '<div class="audit-db">WorkBuddy 数据库校验：共 ' + db.total + ' 个会话，未删除 ' + db.active + ' 个';
    if (db.missing.length) {
      h += '<div class="audit-alert bad">其中 ' + db.missing.length + ' 个未删除的会话找不到日志文件</div>'
         + '<ul class="audit-list">' + db.missing.map(m =>
             '<li><code>' + esc(m.id.slice(0, 8)) + '</code> ' + esc(m.title || '(无标题)')
             + ' <span class="audit-sub">· ' + esc(m.status) + '</span></li>').join('') + '</ul>'
         + '<div class="audit-tip">这些会话的日志已不在任何扫描根里，它们的用量不会计入统计。'
         + '若日志被手动移到别处，用环境变量 <code>WBTD_EXTRA_ROOTS</code> 指定目录（多个用 <code>;</code> 分隔）。</div>';
    } else {
      h += '，<span class="ok">日志齐全</span>';
    }
    h += '</div>';
  } else {
    h += '<div class="audit-db audit-sub">未找到 workbuddy.db，跳过数据库交叉校验</div>';
  }

  if (a.orphans.length) {
    h += '<div class="audit-alert bad">发现 ' + a.orphans.length + ' 个会话日志没被统计</div>'
       + '<ul class="audit-list">' + a.orphans.map(p => '<li><code>' + esc(p) + '</code></li>').join('') + '</ul>'
       + '<div class="audit-tip">这些文件不在 <code>&lt;扫描根&gt;/&lt;一层目录&gt;/&lt;会话&gt;.jsonl</code> 的形状上。'
       + '移到 <code>archive/&lt;批次名&gt;/&lt;原文件名&gt;.jsonl</code> 即可纳入统计。</div>';
  }
  if (a.duplicates.length) {
    h += '<div class="audit-alert">同一会话存在多份副本（已按实时优先去重，不会重复计数）</div>'
       + '<ul class="audit-list">' + a.duplicates.map(d =>
           '<li><code>' + esc(d.sid.slice(0, 8)) + '</code> 共 ' + d.paths.length + ' 份'
           + d.paths.map(p => '<br><span class="audit-sub"><code>' + esc(p) + '</code></span>').join('')
           + '</li>').join('') + '</ul>';
  }
  if (!a.orphans.length && !a.duplicates.length && !(a.db && a.db.missing.length)) {
    h += '<div class="ok" style="margin-top:10px">✓ 未发现遗漏或重复，统计范围完整</div>';
  }
  box.innerHTML = h;
}

function renderAll(){
  computeView();
  PAGE = 1;                     // 切换时间区间后回到第一页
  renderKpis();
  drawTrend();
  drawCredit();
  drawApiCost();
  drawModels();
  renderTable();
  renderAudit();
  const w = windowRange();
  // 自定义模式下方已有日期输入框，这里不再重复显示区间
  document.getElementById('rangeHint').textContent =
    (w.from && RANGE !== 'custom') ? `${w.from} ~ ${w.to}` : '';
}

const dateRangeEl = document.getElementById('dateRange');
const dateFromEl = document.getElementById('dateFrom');
const dateToEl = document.getElementById('dateTo');

// 日期选择限定在已有数据范围内，避免选出一段空区间
(function initDateBounds(){
  const all = D.byDay.map(x => x.d);
  if (!all.length) return;
  [dateFromEl, dateToEl].forEach(el => { el.min = all[0]; el.max = all[all.length - 1]; });
})();

function syncCustomInputs(){
  dateFromEl.value = CUSTOM.from || '';
  dateToEl.value = CUSTOM.to || '';
}

function onCustomDateChange(){
  let f = dateFromEl.value, t = dateToEl.value;
  if (f && t && f > t) {                 // 起止填反了自动对调
    [f, t] = [t, f];
    dateFromEl.value = f; dateToEl.value = t;
  }
  CUSTOM = {from: f, to: t};
  if (RANGE === 'custom') renderAll();
}
dateFromEl.onchange = onCustomDateChange;
dateToEl.onchange = onCustomDateChange;

const SRC_LABEL = {all: '全部', wb: 'WorkBuddy', dsh: 'DSH'};
function renderSrcSeg(){
  const host = document.getElementById('srcSeg');
  // 只有一个来源时不出现「全部」——选它和选那个来源完全等价，纯属噪音
  const opts = SRC_AVAIL.length === 1 ? SRC_AVAIL.slice() : ['all'].concat(SRC_AVAIL);
  host.innerHTML = opts.map(s =>
    `<button data-s="${s}"${s === SRC ? ' class="on"' : ''}>${SRC_LABEL[s] || s}</button>`).join('');
  host.querySelectorAll('button').forEach(btn => {
    btn.onclick = () => {
      SRC = btn.dataset.s;
      renderSrcSeg();
      renderAll();
    };
  });
}
renderSrcSeg();

document.querySelectorAll('#rangeSeg button').forEach(btn => {
  btn.onclick = () => {
    RANGE = btn.dataset.r;
    document.querySelectorAll('#rangeSeg button').forEach(b => b.classList.toggle('on', b === btn));
    if (RANGE === 'custom') {
      // 首次进入自定义，默认填最近 7 天，省得空白
      if (!CUSTOM.from || !CUSTOM.to) {
        const all = D.byDay.map(x => x.d);
        CUSTOM.to = all[all.length - 1];
        CUSTOM.from = all[Math.max(0, all.length - 7)];
        syncCustomInputs();
      }
      dateRangeEl.hidden = false;
    } else {
      dateRangeEl.hidden = true;
    }
    renderAll();
  };
});

// 支持 ?range=all / ?range=30 这类链接：方便分享某个区间，也让自动截图不必点按钮
(function () {
  const want = new URLSearchParams(location.search).get('range');
  if (!want) return;
  const btn = document.querySelector('#rangeSeg button[data-r="' + want + '"]');
  if (btn) btn.click();
})();

// 归档会话提示：让「数字比预期少」时能一眼看出是否漏读了归档
if (D.archivedSessions) {
  const el = document.getElementById('arcHint');
  if (el) el.innerHTML = ` · 含归档 ${D.archivedSessions} 个会话`;
  el && (el.title = '已从 ' + D.archiveRoot + ' 读取');
}

renderAll();
</script>
</body>
</html>
"""

if __name__ == "__main__":
    sys.exit(main())
