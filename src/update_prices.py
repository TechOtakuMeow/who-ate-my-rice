# -*- coding: utf-8 -*-
# 白饭账本 · who-ate-my-rice
# Copyright (C) 2026 TechOtakuMeow
# SPDX-License-Identifier: GPL-3.0-or-later

"""
价格表体检：看看 pricing.toml 里哪些价格该重新核对了。

    python update_prices.py

本脚本**不联网**。厂商价目页结构各异，自动抓取容易悄悄抓错，
所以这里只做两件事：算出每条价格陈旧了多少天，把出处列出来供你核对。

改价格的正确姿势：
    打开 pricing.toml → 照 source 去看官网现价 → 改数字 → 把 updated 改成当天。

懒得逐条翻页的话，把 docs/update-prices-with-agent.md 整段丢给 WorkBuddy / DSH
这类助手，那边写了每个条目的出处、单位换算和匹配顺序的坑。
"""
import datetime
import os
import sys
import tomllib

HERE = os.path.dirname(os.path.abspath(__file__))
PRICING_PATH = os.environ.get("WBTD_PRICING") or os.path.join(HERE, "pricing.toml")
STALE_DAYS = 90          # 超过这个天数就提醒


def parse_date(s):
    try:
        return datetime.date.fromisoformat((s or "").strip()[:10])
    except Exception:
        return None


def price_of(entry):
    """把一条价格的单价整理成"输入/缓存/输出"三个数，分时的取高峰档。"""
    tier = entry.get("peak") if isinstance(entry.get("peak"), dict) else entry
    return (tier.get("input"), tier.get("cache_hit"), tier.get("output"))


def scan_unpriced():
    """扫一遍本地日志，列出「日志里有、价格表里没有」的模型，按调用量排序。"""
    try:
        import build_dashboard as bd
    except Exception as e:                                   # noqa: BLE001
        return None, "跳过（导入扫描模块失败：%s）" % e
    try:
        files, _ = bd.collect_log_files()
    except Exception as e:                                   # noqa: BLE001
        return None, "跳过（扫描日志失败：%s）" % e
    if not files:
        return None, "跳过（没找到会话日志）"

    agg = {}
    for path in files:
        for o in bd.iter_records(path):
            got = bd.parse_usage(o)
            if not got:
                continue
            model = (o.get("providerData") or {}).get("model")
            if not model or bd.resolve_model(model)[1]:
                continue
            a = agg.setdefault(model, {"calls": 0, "tokens": 0})
            a["calls"] += 1
            a["tokens"] += got[3] + got[4]          # 输入 + 输出
    return agg, "%d 个日志文件" % len(files)


def main():
    if not os.path.exists(PRICING_PATH):
        print("找不到价格表：%s" % PRICING_PATH)
        print("从仓库复制一份 pricing.toml 过来，或用环境变量 WBTD_PRICING 指定路径。")
        return 1

    with open(PRICING_PATH, "rb") as f:
        data = tomllib.load(f)

    meta = data.get("meta") or {}
    models = data.get("models") or {}
    today = datetime.date.today()

    print("=" * 74)
    print("价格表：%s" % PRICING_PATH)
    print("表头日期：%s    汇率：%s（%s）"
          % (meta.get("updated") or "未标注",
             meta.get("usd_cny") or "-", meta.get("usd_cny_date") or "未标注"))
    print("=" * 74)

    stale = []
    for key, entry in models.items():
        d = parse_date(entry.get("updated"))
        age = (today - d).days if d else None
        cur = entry.get("currency", "CNY")
        inp, hit, out = price_of(entry)
        flag = ""
        if age is None:
            flag = "  ← 没写核对日期"
            stale.append((key, None))
        elif age > STALE_DAYS:
            flag = "  ← 已 %d 天未核对" % age
            stale.append((key, age))
        print("\n[%s]" % key)
        print("  匹配      %s" % "、".join(entry.get("match") or ["（仅精确名）"]))
        print("  单价(%s/百万)  输入 %s / 缓存 %s / 输出 %s%s"
              % (cur, inp, hit, out, "（分时计价，取高峰档）" if entry.get("peak") else ""))
        print("  核对日期  %s" % (entry.get("updated") or "未标注"))
        if entry.get("source"):
            print("  出处      %s" % entry["source"])
        if flag:
            print("  " + flag.strip())

    print("\n" + "-" * 74)
    if stale:
        print("有 %d 条价格需要复查：" % len(stale))
        for k, age in stale:
            print("  · %s%s" % (k, "（%d 天）" % age if age else "（无日期）"))
        print("\n改完记得把该条的 updated 改成今天：%s" % today.isoformat())
    else:
        print("全部价格都在 %d 天内核对过。" % STALE_DAYS)

    # 日志里出现了、价格表里没有的模型——最该补的就是这些
    if "--no-scan" not in sys.argv:
        agg, note = scan_unpriced()
        print("\n" + "-" * 74)
        if agg is None:
            print("未定价扫描：" + note)
        elif not agg:
            print("未定价扫描：日志里的模型都有价格（%s）。" % note)
        else:
            total_calls = sum(v["calls"] for v in agg.values())
            total_tok = sum(v["tokens"] for v in agg.values())
            print("未定价扫描：%d 个模型、%d 次调用、%.2f M token 没有价格（%s）"
                  % (len(agg), total_calls, total_tok / 1e6, note))
            print("这些调用只统计了 token，没有计入金额。按调用量排序：\n")
            print("  %-26s %8s %10s" % ("模型", "调用", "token(M)"))
            for m, v in sorted(agg.items(), key=lambda kv: -kv[1]["calls"])[:15]:
                print("  %-26s %8d %10.3f" % (m, v["calls"], v["tokens"] / 1e6))
            print("\n  → 常用的那几个，按上面示例的格式在 pricing.toml 里补一条即可。")

    print("\n提示：这个脚本不会联网，厂商调价也不会自动同步——只能人工核对。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
