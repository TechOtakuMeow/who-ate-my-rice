# -*- coding: utf-8 -*-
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
from collections import defaultdict

import build_dashboard as bd

# 价格表与分时规则统一在 build_dashboard.py 里维护，这里只做统计汇总


def main():
    files = glob.glob(os.path.expanduser("~/.workbuddy/projects/*/*.jsonl"))
    if not files:
        print("没找到日志")
        return

    agg = defaultdict(lambda: defaultdict(float))
    days = defaultdict(lambda: defaultdict(float))

    for path in files:
        for o in bd.iter_records(path):
            got = bd.parse_usage(o)
            if not got:
                continue
            hit, miss, _write, _tot, out, _credit = got
            ts = o.get("timestamp") or 0
            model = (o.get("providerData") or {}).get("model") or "unknown"
            fam = bd.api_family(model)

            dt = datetime.datetime.fromtimestamp(ts / 1000) if ts else datetime.datetime.now()
            slot = "peak" if bd.is_peak(dt) else "off"

            cost, full = bd.api_cost(hit, miss, out, model, dt)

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
    print("按 DeepSeek 官方 API 价估算（人民币，含高峰/空闲分时）")
    print("=" * 62)
    print("总花费        : %.2f 元" % total)
    print("如果无缓存    : %.2f 元  （缓存省下 %.2f 元，%.1f%%）"
          % (full, full - total, (1 - total / full) * 100 if full else 0))
    print("input  合计   : %.2f M  （命中 %.2f M / 未命中 %.2f M）"
          % ((hit + miss) / 1e6, hit / 1e6, miss / 1e6))
    print("output 合计   : %.2f M" % (out / 1e6))
    print("每百万 input  : %.2f 元" % (total / ((hit + miss) / 1e6) if (hit + miss) else 0))
    print()

    print("%-8s %-6s %10s %10s %10s %10s" % ("模型", "时段", "调用", "命中M", "未命中M", "费用元"))
    print("-" * 62)
    for (fam, slot), v in sorted(agg.items(), key=lambda kv: -kv[1]["cost"]):
        print("%-8s %-6s %10d %10.2f %10.2f %10.2f"
              % (fam, "高峰" if slot == "peak" else "空闲",
                 int(v["calls"]), v["hit"] / 1e6, v["miss"] / 1e6, v["cost"]))
    print("-" * 62)
    print("%-8s %-6s %10d %10.2f %10.2f %10.2f"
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
    print("说明：模型名按 family 归类（含 pro 走 pro 价，其余走 flash 价）；")
    print("      未计法定节假日（11 月无），未计 Search/Fetch/OCR/语音等附加服务。")


if __name__ == "__main__":
    main()
