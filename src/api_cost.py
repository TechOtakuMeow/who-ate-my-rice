# -*- coding: utf-8 -*-
# 白饭账本 · who-ate-my-rice
# Copyright (C) 2026 TechOtakuMeow
# SPDX-License-Identifier: GPL-3.0-or-later

"""
按 DeepSeek 官方 API 价格，估算本机全部调用的等价花费（人民币）。

价格来源：https://api-docs.deepseek.com/zh-cn/quick_start/pricing/
单位：元 / 百万 tokens
高峰时段：北京时间周一至周五（不含法定节假日）9:00-12:00、14:00-18:00
其余时段（含周末、节假日全天）为空闲时段，单价减半。
"""
import datetime
import glob
import os
import sys
from collections import defaultdict

# 嵌入式 Python（完整版用的那种）不会自动把脚本目录加进 sys.path，这里显式补上
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import build_dashboard as bd

# 价格表与分时规则统一在 build_dashboard.py 里维护，这里只做统计汇总


def main():
    # 与面板共用同一套扫描逻辑：实时日志 + archive/ 归档，按会话去重
    files, _archived = bd.collect_log_files()
    if not files:
        print("没找到日志")
        return

    agg = defaultdict(lambda: defaultdict(float))
    days = defaultdict(lambda: defaultdict(float))
    unpriced = {"calls": 0, "tokens": 0, "models": set()}

    for path in files:
        for o in bd.iter_records(path):
            got = bd.parse_usage(o)
            if not got:
                continue
            hit, miss, _write, _tot, out, _credit = got
            ts = o.get("timestamp") or 0
            model = (o.get("providerData") or {}).get("model") or "unknown"
            row_key, _entry = bd.resolve_model(model)
            fam = row_key or "未定价"

            dt = datetime.datetime.fromtimestamp(ts / 1000) if ts else datetime.datetime.now()
            slot = "peak" if bd.is_peak(dt) else "off"

            cost, full = bd.api_cost(hit, miss, out, model, dt)
            if cost is None:                      # 价格表里没有这个模型
                unpriced["calls"] += 1
                unpriced["tokens"] += hit + miss + out
                unpriced["models"].add(model)
                cost = full = 0.0

            k = (fam, slot)
            agg[k]["hit"] += hit
            agg[k]["miss"] += miss
            agg[k]["out"] += out
            agg[k]["cost"] += cost
            agg[k]["full"] += full
            agg[k]["calls"] += 1

            d = dt.strftime("%Y-%m-%d")
            days[d]["cost"] += cost
            days[d]["hit"] += hit
            days[d]["miss"] += miss
            days[d]["out"] += out

    total = sum(v["cost"] for v in agg.values())
    full = sum(v["full"] for v in agg.values())
    hit = sum(v["hit"] for v in agg.values())
    miss = sum(v["miss"] for v in agg.values())
    out = sum(v["out"] for v in agg.values())

    print("=" * 62)
    print("按 pricing.toml 估算（人民币，含分时与汇率折算）")
    print("=" * 62)
    print("总花费        : %.2f 元" % total)
    print("如果无缓存    : %.2f 元  （缓存省下 %.2f 元，%.1f%%）"
          % (full, full - total, (1 - total / full) * 100 if full else 0))
    print("input  合计   : %.2f M  （命中 %.2f M / 未命中 %.2f M）"
          % ((hit + miss) / 1e6, hit / 1e6, miss / 1e6))
    print("output 合计   : %.2f M" % (out / 1e6))
    print("每百万 input  : %.2f 元" % (total / ((hit + miss) / 1e6) if (hit + miss) else 0))
    print()

    print("%-16s %-6s %8s %10s %10s %10s" % ("价格条目", "时段", "调用", "命中M", "未命中M", "费用元"))
    print("-" * 62)
    for (fam, slot), v in sorted(agg.items(), key=lambda kv: -kv[1]["cost"]):
        print("%-16s %-6s %8d %10.2f %10.2f %10.2f"
              % (fam, "高峰" if slot == "peak" else "空闲",
                 int(v["calls"]), v["hit"] / 1e6, v["miss"] / 1e6, v["cost"]))
    print("-" * 62)
    print("%-16s %-6s %8d %10.2f %10.2f %10.2f"
          % ("合计", "", sum(int(v["calls"]) for v in agg.values()),
             hit / 1e6, miss / 1e6, total))
    print()

    print("%-12s %12s %12s %12s" % ("日期", "费用元", "命中M", "未命中M"))
    print("-" * 52)
    for d in sorted(days):
        v = days[d]
        print("%-12s %12.2f %12.2f %12.2f"
              % (d, v["cost"], v["hit"] / 1e6, v["miss"] / 1e6))

    print()
    if unpriced["calls"]:
        print("⚠ 未定价：%d 次调用 / %.2f M token，未计入上方金额"
              % (unpriced["calls"], unpriced["tokens"] / 1e6))
        print("   涉及模型：" + "、".join(sorted(unpriced["models"])))
        print("   在 pricing.toml 里补一条即可纳入统计。")
    else:
        print("全部调用均已定价。")
    print()
    print("说明：单价来自 pricing.toml（%s），未计法定节假日、折扣与赠送额度；"
          % bd.PRICING_SOURCE)
    print("      未计 Search/Fetch/OCR/语音等附加服务。仅供参考，不是账单。")


if __name__ == "__main__":
    main()
