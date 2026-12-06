# -*- coding: utf-8 -*-
# 白饭账本 · who-ate-my-rice
# Copyright (C) 2026 TechOtakuMeow
# SPDX-License-Identifier: GPL-3.0-or-later

"""造一份「像真人用出来的」演示数据，用来生成 README 的预览图。

真实用量的样子是：有的天很闲有的天很忙、周末明显掉、偶尔空一天、
缓存命中率会在长间隔之后掉一次、同一段时间里换着用不同模型。
之前那张预览图每天柱子一根比一根高、命中率一条直线 96.4%，一眼假。

    python tools/make_demo_data.py <输出目录>

生成结构：
    <输出目录>/projects/<项目目录>/<会话>.jsonl     WorkBuddy 侧
    <输出目录>/dsh/.../sessions/session-*.json      DeepSeekHarness 侧

固定随机种子，每次生成的数据一致，预览图可复现。不含任何真实内容。
"""
import json
import os
import random
import sys
import uuid
from datetime import datetime, timedelta

SEED = 20261205
START = datetime(2026, 11, 6)
DAYS = 30

# 项目名 → 目录名（build_dashboard.clean_project 会把 Desktop- 之后的部分当项目名）
PROJECTS = [
    ("c-Users-demo-Desktop-质检实验室", 0.34),
    ("c-Users-demo-Desktop-合同评审", 0.24),
    ("c-Users-demo-WorkBuddy-main", 0.26),
    ("c-Users-demo-WorkBuddy-2026-11-20-09-14-02", 0.16),
]

MODELS = [
    ("deepseek-v4.1-flash", 0.62),
    ("glm-5.3", 0.20),
    ("kimi-k3.1-pro", 0.12),
    ("minimax-m4", 0.06),
]

TITLES = [
    "整理实验室仪器清单", "给老板写周报", "对比两家 GC 报价", "改合同里的付款条款",
    "算一下这批原料成本", "把检测项目按产品线分类", "做个采购申请模板",
    "查一下标准里对水分的要求", "把这周的用量算清楚", "写个脚本批量改名",
    "看看缓存命中率为什么掉了", "翻译一段英文标准", "整理会议纪要",
    "核对三家供应商的资质", "生成一份仪器验收清单", "分析上个月的检测数据",
]


def pick(weighted, rnd):
    r = rnd.random()
    acc = 0.0
    for item, w in weighted:
        acc += w
        if r <= acc:
            return item
    return weighted[-1][0]


def day_volume(d):
    """当天开几个会话。周末明显少、工作日偶尔也整天没动、11-23 空一天。"""
    r = random.Random(SEED + d.toordinal())     # 用日期当种子，同一天结果固定
    if d.strftime("%m-%d") == "11-23":
        return 0
    if d.weekday() >= 5:                        # 周末
        return r.randint(0, 3)
    if r.random() < 0.12:                       # 工作日也有整天不用的
        return 0
    return r.randint(3, 12)


def main():
    if len(sys.argv) < 2:
        print("用法: python tools/make_demo_data.py <输出目录>")
        return 2
    out = sys.argv[1]
    projects = os.path.join(out, "projects")
    os.makedirs(projects, exist_ok=True)
    rnd = random.Random(SEED)

    total_sessions = 0
    for i in range(DAYS):
        d = START + timedelta(days=i)
        n = day_volume(d)
        if not n:
            continue
        # 当天从早上 8 点半到晚上 11 点之间散开
        for _ in range(n):
            proj = pick(PROJECTS, rnd)
            sid = str(uuid.UUID(int=rnd.getrandbits(128)))
            write_session(projects, proj, sid, d, rnd)
            total_sessions += 1

    write_dsh(out, rnd)
    print("生成 %d 个 WorkBuddy 会话 + DSH 数据 → %s" % (total_sessions, out))
    return 0


def write_session(projects, proj, sid, d, rnd):
    folder = os.path.join(projects, proj)
    os.makedirs(folder, exist_ok=True)
    # 会话开始时间：当天 8:30–22:30 之间
    start = d.replace(hour=8, minute=30) + timedelta(minutes=rnd.randint(0, 840))
    turns = rnd.randint(3, 28)
    if rnd.random() < 0.08:                 # 少数超长会话
        turns = rnd.randint(40, 90)

    # 会话级缓存命中率：多数 0.93~0.99，少数明显偏低（换话题、长间隔后缓存失效）
    if rnd.random() < 0.12:
        hit_rate = rnd.uniform(0.68, 0.86)
    else:
        hit_rate = rnd.uniform(0.90, 0.99)

    model = pick(MODELS, rnd)
    rows = [{"type": "ai-title", "aiTitle": rnd.choice(TITLES)}]
    ts = start
    for _ in range(turns):
        ts += timedelta(minutes=rnd.randint(1, 14), seconds=rnd.randint(0, 59))
        # 单轮输入 8k~120k，越往后上下文越大
        base_in = rnd.randint(6000, 40000) + rnd.randint(0, 3000) * min(turns, 20)
        miss = int(base_in * (1 - hit_rate) * rnd.uniform(0.7, 1.3))
        hit = max(base_in - miss, 1000)
        out_tok = rnd.randint(180, 2600)
        # 积分按模型量级给个合理值
        credit = round((hit * 0.06 + miss * 0.9 + out_tok * 0.7) / 1000, 2)
        rows.append({
            "timestamp": int(ts.timestamp() * 1000),
            "type": "assistant",
            "providerData": {
                "model": model,
                "rawUsage": {
                    "prompt_cache_hit_tokens": hit,
                    "prompt_cache_miss_tokens": miss,
                    "completion_tokens": out_tok,
                    "credit": credit,
                },
            },
        })

    path = os.path.join(folder, sid + ".jsonl")
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def write_dsh(out, rnd):
    """DSH 侧：只有会话级累计，模型不同、量级小一些。"""
    base = os.path.join(out, "dsh", "storages", "session_projcache", "sessions")
    os.makedirs(base, exist_ok=True)
    dsh_models = ["deepseek-flash", "deepseek-pro"]
    for i in range(14):
        d = START + timedelta(days=rnd.randint(0, DAYS - 1))
        if d.strftime("%m-%d") == "11-23":
            continue
        ts = d.replace(hour=9, minute=0) + timedelta(minutes=rnd.randint(0, 600))
        model = rnd.choice(dsh_models)
        hit = rnd.randint(40000, 900000)
        miss = int(hit * rnd.uniform(0.02, 0.18))
        out_tok = rnd.randint(400, 5000)
        rec = {"record": {
            "identity": {"createdAt": int(ts.timestamp() * 1000), "cwd": "/demo",
                         "formatVersion": 4},
            "rows": {
                "tokenUsage": {"val": {"totals": {
                    "cacheReadTokens": hit,
                    "uncachedInputTokens": miss,
                    "outputTokens": out_tok,
                    "cacheWriteTokens": 0,
                }}},
                "modelSelection": {"val": {"lastUsed": {
                    "provider": "deepseek-account", "model": model}}},
                "title": {"val": "dsh 演示会话 %d" % (i + 1)},
            },
        }}
        name = "session-%s.json" % str(uuid.UUID(int=rnd.getrandbits(128)))
        with open(os.path.join(base, name), "w", encoding="utf-8") as f:
            json.dump(rec, f, ensure_ascii=False)


if __name__ == "__main__":
    sys.exit(main())
