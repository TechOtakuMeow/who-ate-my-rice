# -*- coding: utf-8 -*-
"""
扫描 ~/.workbuddy/projects 下的会话日志，生成单文件可视化面板 token_dashboard.html。

    python build_dashboard.py
"""
import datetime
import glob
import json
import os
import re
import sys
from collections import defaultdict

ROOT = os.environ.get("WBTD_ROOT") or os.path.expanduser("~/.workbuddy/projects")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "token_dashboard.html")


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


# DeepSeek 官方 API 价（元 / 百万 token）
# 来源 https://api-docs.deepseek.com/zh-cn/quick_start/pricing/
# 高峰：北京时间周一至周五 9:00-12:00、14:00-18:00；其余为空闲（单价减半）
API_PRICES = {
    "flash": {
        "peak": {"hit": 0.04, "miss": 2.0, "out": 8.0},
        "off": {"hit": 0.02, "miss": 1.0, "out": 4.0},
    },
    "pro": {
        "peak": {"hit": 0.30, "miss": 9.0, "out": 27.0},
        "off": {"hit": 0.15, "miss": 4.5, "out": 13.5},
    },
}


def api_family(model):
    return "pro" if "pro" in (model or "").lower() else "flash"


def is_peak(dt):
    if dt.weekday() >= 5:
        return False
    return (9 <= dt.hour < 12) or (14 <= dt.hour < 18)


def api_cost(hit, miss, out, model, dt):
    """实际花费，以及假设全部未命中时的花费（用来算缓存省了多少）。"""
    p = API_PRICES[api_family(model)]["peak" if is_peak(dt) else "off"]
    cost = hit / 1e6 * p["hit"] + miss / 1e6 * p["miss"] + out / 1e6 * p["out"]
    full = (hit + miss) / 1e6 * p["miss"] + out / 1e6 * p["out"]
    return cost, full


def iter_records(path):
    with open(path, encoding="utf-8", errors="ignore") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except Exception:
                continue


def main():
    files = glob.glob(os.path.join(ROOT, "*", "*.jsonl"))
    if not files:
        print("没找到会话日志: " + ROOT)
        return 1

    sessions = []
    by_day = defaultdict(lambda: defaultdict(int))
    by_model = defaultdict(lambda: defaultdict(int))
    model_day = defaultdict(lambda: defaultdict(lambda: defaultdict(int)))
    model_kind = {}
    totals = defaultdict(int)
    sidebar_titles = load_sidebar_titles()

    for path in files:
        project = clean_project(os.path.basename(os.path.dirname(path)))
        sid = os.path.basename(path)[:-6]
        rounds = []
        agg = defaultdict(int)
        ai_title = None

        for o in iter_records(path):
            if o.get("type") == "ai-title" and o.get("aiTitle"):
                ai_title = o["aiTitle"]          # 后出现的覆盖前面的
                continue
            got = parse_usage(o)
            if not got:
                continue
            hit, miss, write, ptotal, out, credit = got
            ts = o.get("timestamp") or 0
            model = (o.get("providerData") or {}).get("model") or "unknown"
            dt_obj = (datetime.datetime.fromtimestamp(ts / 1000) if ts
                      else datetime.datetime.fromtimestamp(os.path.getmtime(path)))
            d = dt_obj.strftime("%Y-%m-%d")
            cost, cost_full = api_cost(hit, miss, out, model, dt_obj)
            rounds.append([int(ts), hit, miss, out, round(credit, 4), round(cost, 4), d, model])
            agg["hit"] += hit
            agg["miss"] += miss
            agg["prompt"] += ptotal
            agg["out"] += out
            agg["credit"] += credit
            agg["cost"] += cost
            agg["cost_full"] += cost_full
            agg["calls"] += 1
            for k, v in (("prompt", ptotal), ("hit", hit), ("miss", miss), ("out", out),
                         ("credit", credit), ("cost", cost), ("cost_full", cost_full)):
                by_day[d][k] += v
            by_day[d]["calls"] += 1
            by_model[model]["prompt"] += ptotal
            by_model[model]["hit"] += hit
            by_model[model]["miss"] += miss
            by_model[model]["out"] += out
            by_model[model]["credit"] += credit
            by_model[model]["cost"] += cost
            by_model[model]["calls"] += 1

            md = model_day[model][d]
            md["hit"] += hit
            md["miss"] += miss
            md["out"] += out
            md["credit"] += credit
            md["cost"] += cost
            md["calls"] += 1

        if not agg["calls"]:
            continue
        rounds.sort(key=lambda r: r[0])
        for k in agg:
            totals[k] += agg[k]
        sessions.append({
            "id": sid[:8],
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
        "todayCost": round(today_cost, 2),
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
    html = TEMPLATE.replace("__DATA__", payload).replace("__STAMP__", data["generatedAt"])

    with open(OUT, "w", encoding="utf-8") as f:
        f.write(html)

    rate = 100.0 * totals["hit"] / totals["prompt"] if totals["prompt"] else 0
    print("已生成: " + OUT)
    print("会话 %d 个 / 调用 %d 次 / prompt %s / 命中率 %.2f%% / 积分 %.2f / API 约 %.2f 元" % (
        len(sessions), totals["calls"], f"{totals['prompt']:,}", rate,
        totals["credit"], totals["cost"]))
    return 0


TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Token 用量、缓存命中率与积分</title>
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
  .toolbar{display:flex;align-items:center;gap:12px;margin-bottom:14px;flex-wrap:wrap}
  .seg{display:inline-flex;background:#eef1f4;border-radius:8px;padding:2px;gap:2px}
  .seg button{border:0;background:transparent;padding:5px 12px;font-size:12.5px;color:#5b6470;
    border-radius:6px;cursor:pointer;font-family:inherit;transition:color .12s}
  .seg button:hover{color:#2b3440}
  .seg button.on{background:#fff;color:#1f2a33;font-weight:600;box-shadow:0 1px 2px rgba(0,0,0,.08)}
  .rangehint{font-size:12px;color:#9aa2ad}
  .kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(168px,1fr));gap:12px;margin-bottom:26px}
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
  .zero{color:#c3c9d1;font-weight:500}
  th small{font-size:10px;font-weight:400;color:#a3aab4;margin-left:1px}
  .detail td{background:#fbfcfd;padding:14px 10px 18px}
  .roundwrap{position:relative}
  .dlab{color:var(--sub);font-size:12px;margin-bottom:6px;display:flex;gap:14px;flex-wrap:wrap}
  .foot{color:var(--sub);font-size:12.5px;line-height:1.75}
  .foot code{background:#eef1f4;padding:1px 5px;border-radius:4px;font-size:12px}
  .empty{color:var(--sub);padding:12px 0}
  @media (max-width:900px){
    th,td{padding:7px 6px}
  }
  @media (max-width:640px){
    .kpis{grid-template-columns:repeat(2,1fr)}
    th,td{padding:6px 5px;font-size:12px}
  }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>Token 用量、缓存命中率与积分</h1>
    <div class="stamp">数据快照 __STAMP__ · 本地会话日志统计<br>
      <span style="font-size:11.5px;opacity:.75">双击同目录的 launch.bat 可更新快照</span></div>
  </header>

  <div class="toolbar">
    <div class="seg" id="rangeSeg">
      <button data-r="7">近 7 天</button>
      <button data-r="30">近 30 天</button>
      <button data-r="month" class="on">本月</button>
      <button data-r="last">上月</button>
      <button data-r="all">全部</button>
    </div>
    <span class="rangehint" id="rangeHint"></span>
  </div>
  <div class="kpis" id="kpis"></div>

  <section>
    <h2>按天趋势</h2>
    <p class="hint">柱状为 input token 的构成，折线为当天整体命中率（右轴）。命中率很高，所以柱子几乎全绿——柱顶那一小截红色就是未命中。</p>
    <div class="legend">
      <span><i style="background:#2b8a6f"></i>命中缓存</span>
      <span><i style="background:#e07a5f"></i>未命中</span>
      <span><i style="background:#2f6fb3"></i>命中率</span>
    </div>
    <div id="dayChart"></div>
  </section>

  <section id="creditSection">
    <h2>每日积分消耗</h2>
    <p class="hint">柱为当天实际消耗的积分，折线为「每百万 input token 花多少积分」——这条线越低，说明读同样多的内容花得越少。</p>
    <div class="legend">
      <span><i style="background:#2f6fb3"></i>积分消耗</span>
      <span><i style="background:#7fa7cf"></i>每百万 token 积分</span>
    </div>
    <div id="creditChart"></div>
  </section>

  <section>
    <h2>每日直连消费</h2>
    <p class="hint">柱为当天从 DeepSeek 开放平台实际扣掉的费用（仅「直连」计费的模型），折线为「每百万 input 花多少钱」。走积分抵扣的调用不产生这笔费用。</p>
    <div class="legend">
      <span><i style="background:#c0504d"></i>直连实付</span>
      <span><i style="background:#e39b96"></i>每百万 input 花费</span>
    </div>
    <div id="apiChart"></div>
  </section>

  <section id="modelSection">
    <h2>按模型</h2>
    <p class="hint">同一批日志里出现过的模型及其缓存表现。</p>
    <div id="modelList"></div>
  </section>

  <section id="sessSection">
    <h2>会话明细</h2>
    <p class="hint">点击任意一行查看该会话逐轮命中率曲线。表头可排序。</p>
    <div id="sessTable"></div>
  </section>

  <section>
    <h2>怎么读这些数</h2>
    <div class="foot">
      <p><b>命中率</b> = 命中缓存的 input token ÷ input token 总量。命中部分通常按更低单价计费，也可能更快，所以这个数越高越省。</p>
      <p><b>首轮天然偏低</b>：新开会话时上下文要首次写入缓存，这一轮几乎全算未命中。第 2 轮起复用前文，命中率会跳到 90% 以上。所以不要用单轮数据判断优劣。</p>
      <p><b>拉低命中率的常见原因</b>：频繁新开会话；在会话里改动系统提示或大段文件内容导致前缀失效；两次提问间隔太久，缓存已过期；每轮都塞入大量新文件。 </p>
      <p><b>积分性价比线</b>：把当前区间内「积分折算」的总金额除以「积分消耗」的总积分，得到 1 千积分等价多少钱。买积分的单价低于这个数，就比直接调 API 划算；高于它则相反。因为积分与 API 价严格等比（缓存命中、高峰时段都一样跟随），这个数在不同区间之间基本稳定，可以直接拿来比价。</p>
      <p><b>两种计费方式</b>：<span class="tag tg-c">积分</span> 走 WorkBuddy 套餐，扣的是积分，<b>不产生现金支出</b>；<span class="tag tg-d">直连</span> 走 DeepSeek 开放平台按 token 实付，<b>不扣积分</b>（日志里 credit 为 0）；<span class="tag tg-f">免费</span> 是平台免费额度。页面上凡是标「元」的（「直连花费」「API 消费」「每日直连消费」）<b>都只统计直连模型，是真实花掉的钱</b>；积分部分折算的金额只用于横向比性价比，不是账单。</p>
      <p><b>积分怎么来的</b>：本地日志里每条模型回复都带一个 <code>credit</code> 字段，这里把它逐条累加，所以能拆到天、到会话、到模型。因计费规则可能调整，<b>官方数字以 WorkBuddy 官网为准</b>：应用内点左下角头像 → 设置 → 套餐与积分；或到官网右上角头像 → 个人中心 → 套餐与用量 → 积分消耗明细。</p>
      <p><b>积分和命中率的关系</b>：命中缓存的 token 单价低，未命中的按全价。所以「每百万 token 积分」这条线往上走，通常意味着那段时间新开会话多、或每轮灌入了大量新内容。</p>
      <p style="margin-top:10px">数据来自 <code>~/.workbuddy/projects/&lt;项目&gt;/&lt;会话&gt;.jsonl</code> 中每条回复的 usage 字段。要更新快照，重跑 <code>build_dashboard.py</code>（或双击 <code>launch.bat</code>）。</p>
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
  const pc = t.promptCredit || t.prompt;   // 分母只算扣积分的模型
  const perM = pc ? t.credit / (pc / 1e6) : 0;
  // 平衡点：这批用量如果改走 API 要花多少 ÷ 实际消耗的积分
  const balance = t.credit > 0 ? t.costCredit / t.credit * 1000 : 0;
  const items = [
    {lab:'积分消耗', val:t.credit.toFixed(2), unit:'积分', note:`每百万 input ${perM.toFixed(2)} 积分`, color:'#2f6fb3'},
    {lab:'直连花费', val:(t.costDirect||0).toFixed(2), unit:'元', note:`积分折算 ${(t.costCredit||0).toFixed(2)} 元`, color:'#c0504d'},
    {lab:'积分性价比线', val: balance ? balance.toFixed(2) : '—', unit: balance ? '元/千积分' : '',
      note:'低于此价买积分更划算'},
    {lab:'缓存命中率', val:pct(t.hit,t.prompt), note:`命中 ${fmt(t.hit)} / 共 ${fmt(t.prompt)}`},
    {lab:'input', val:fmt(t.prompt), note:`未命中 ${fmt(t.miss)} · output ${fmt(t.out)}`},
    {lab:'模型调用', val:t.calls.toLocaleString(), note:`${t.sessions} 个会话`}
  ];
  document.getElementById('kpis').innerHTML = items.map(i => `
    <div class="kpi">
      <div class="lab">${i.lab}</div>
      <div class="val" ${i.color?`style="color:${i.color}"`:''}>${i.val}${i.unit?`<small>${i.unit}</small>`:''}</div>
      <div class="note">${i.note}</div>
    </div>`).join('');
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
  const step = pw / days.length;
  const bw = Math.min(step * 0.5, 64);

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
    s += `<text x="${cx}" y="${H-pad.b+20}" text-anchor="middle" font-size="11.5" fill="#6b7280">${d.d.slice(5)}</text>`;
    if (!d.prompt) return;                       // 空白天不画柱也不连线
    const hh = (d.hit / maxTok) * ph;
    const mh = (d.miss / maxTok) * ph;
    const yTop = pad.t + ph - hh - mh;
    s += `<rect x="${x}" y="${yTop}" width="${bw}" height="${mh}" fill="#e07a5f" rx="2"><title>${d.d} 未命中 ${d.miss.toLocaleString()}</title></rect>`;
    s += `<rect x="${x}" y="${pad.t+ph-hh}" width="${bw}" height="${hh}" fill="#2b8a6f" rx="2"><title>${d.d} 命中 ${d.hit.toLocaleString()}</title></rect>`;
    pts.push([cx, yR(100 * d.hit / d.prompt), 100 * d.hit / d.prompt, d.d]);
  });

  // 命中率折线
  s += `<path d="${pts.map((p,i)=>(i?'L':'M')+p[0]+' '+p[1]).join(' ')}" fill="none" stroke="#2f6fb3" stroke-width="2" stroke-linejoin="round"/>`;
  pts.forEach(p => {
    s += `<circle cx="${p[0]}" cy="${p[1]}" r="3.6" fill="#fff" stroke="#2f6fb3" stroke-width="2"><title>${p[3]} 命中率 ${p[2].toFixed(1)}%</title></circle>`;
    s += `<text x="${p[0]}" y="${p[1]-11}" text-anchor="middle" font-size="11" fill="#2f6fb3" font-weight="600">${p[2].toFixed(1)}%</text>`;
  });

  s += '</svg>';
  host.innerHTML = s;
}

/* ---------- 每日积分 ---------- */
function drawCredit(){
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
  const step = pw / days.length;
  const bw = Math.min(step * 0.5, 58);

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
    s += `<text x="${cx}" y="${H-pad.b+20}" text-anchor="middle" font-size="11.5" fill="#6b7280">${d.d.slice(5)}</text>`;
    if (!d.credit) return;
    const h = (d.credit / maxC) * ph;
    s += `<rect x="${cx-bw/2}" y="${pad.t+ph-h}" width="${bw}" height="${h}" fill="#2f6fb3" rx="2" opacity="0.85"><title>${d.d} 消耗 ${d.credit.toFixed(2)} 积分</title></rect>`;
    s += `<text x="${cx}" y="${pad.t+ph-h-6}" text-anchor="middle" font-size="10.5" fill="#2f6fb3" font-weight="600">${d.credit.toFixed(0)}</text>`;
    const perM = d.prompt ? d.credit / (d.prompt / 1e6) : 0;
    pts.push([cx, yR(perM), perM, d.d]);
  });

  if (pts.length > 1) {
    s += `<path d="${pts.map((p,i)=>(i?'L':'M')+p[0]+' '+p[1]).join(' ')}" fill="none" stroke="#7fa7cf" stroke-width="2" stroke-linejoin="round" stroke-dasharray="5 4"/>`;
  }
  pts.forEach(p => {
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
  const step = pw / days.length;
  const bw = Math.min(step * 0.5, 58);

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
    s += `<text x="${cx}" y="${H-pad.b+20}" text-anchor="middle" font-size="11.5" fill="#6b7280">${d.d.slice(5)}</text>`;
    if (!d.costDirect) return;
    const h = (d.costDirect / maxC) * ph;
    s += `<rect x="${cx-bw/2}" y="${pad.t+ph-h}" width="${bw}" height="${h}" fill="#c0504d" rx="2" opacity="0.85"><title>${d.d} 实付 ${d.costDirect.toFixed(2)} 元</title></rect>`;
    s += `<text x="${cx}" y="${pad.t+ph-h-6}" text-anchor="middle" font-size="10.5" fill="#c0504d" font-weight="600">${d.costDirect.toFixed(1)}</text>`;
    const perM = d.prompt ? d.costDirect / (d.prompt / 1e6) : 0;
    pts.push([cx, yR(perM), perM, d.d]);
  });

  if (pts.length > 1) {
    s += `<path d="${pts.map((p,i)=>(i?'L':'M')+p[0]+' '+p[1]).join(' ')}" fill="none" stroke="#e39b96" stroke-width="2" stroke-linejoin="round" stroke-dasharray="5 4"/>`;
  }
  pts.forEach(p => {
    s += `<circle cx="${p[0]}" cy="${p[1]}" r="3.4" fill="#fff" stroke="#e39b96" stroke-width="2"><title>${p[3]} 每百万 input ${p[2].toFixed(3)} 元</title></circle>`;
  });
  s += '</svg>';
  host.innerHTML = s;
}

const kindTag = k => k === 'credit' ? '<span class="tag tg-c">积分</span>'
  : k === 'free' ? '<span class="tag tg-f">免费</span>'
  : '<span class="tag tg-d">直连</span>';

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
    '<col style="width:22%"><col style="width:8%"><col style="width:8%">' +
    '<col style="width:12%"><col style="width:20%"><col style="width:18%"><col style="width:12%">' +
    '</colgroup><thead><tr><th class="l">模型</th><th class="ctr">计费</th><th>调用</th><th>input</th>' +
    '<th class="ctr">命中率</th><th class="ctr">积分 / API<small>(元)</small></th><th>每百万积分</th></tr></thead><tbody>' +
    ms.map(m => {
      const r = m.prompt ? 100 * m.hit / m.prompt : 0;
      const perM = m.prompt ? m.credit / (m.prompt / 1e6) : 0;
      const isC = m.kind === 'credit';
      let cell = '<span class="dash">—</span>';
      if (isC) {
        const cw = Math.max(2, 100 * m.credit / maxCredit);
        cell = `<div class="credrow"><div class="cbar"><span style="width:${cw.toFixed(1)}%"></span></div><b>${m.credit.toFixed(2)}</b></div>`;
      } else if (m.kind === 'direct') {
        const aw = Math.max(2, 100 * m.cost / maxCostD);
        cell = `<div class="credrow"><div class="cbar api"><span style="width:${aw.toFixed(1)}%"></span></div><b class="api">${m.cost.toFixed(2)}</b></div>`;
      }
      return `<tr><td class="l mono">${esc(m.model)}</td>
        <td class="ctr">${kindTag(m.kind)}</td>
        <td>${m.calls.toLocaleString()}</td>
        <td>${fmt(m.prompt)}</td>
        <td class="ctr"><div class="rate">${ring(r)}<b>${r.toFixed(1)}%</b></div></td>
        <td>${cell}</td>
        <td>${isC ? perM.toFixed(2) : '<span class="dash">—</span>'}</td></tr>`;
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
  let html = `<table class="fixed"><colgroup>
    <col style="width:23%"><col style="width:10%"><col style="width:10%"><col style="width:6%">
    <col style="width:8%"><col style="width:10%"><col style="width:15%"><col style="width:11%"><col style="width:7%">
  </colgroup><thead><tr>
    <th class="l" data-k="project"${arrow('project')}>会话标题</th>
    <th class="l" data-k="start"${arrow('start')}>开始时间</th>
    <th class="l" data-k="end"${arrow('end')}>最后对话</th>
    <th data-k="calls"${arrow('calls')}>轮次</th>
    <th data-k="prompt"${arrow('prompt')}>input</th>
    <th data-k="rate"${arrow('rate')} class="ctr">命中率</th>
    <th data-k="credit"${arrow('credit')} class="ctr">积分</th>
    <th data-k="cost"${arrow('cost')} class="ctr" title="从 DeepSeek 开放平台实际扣除的费用，只统计直连计费的模型">API 消费<small>(元)</small></th>
    <th data-k="out"${arrow('out')}>output</th>
  </tr></thead><tbody>`;

  arr.forEach(s => {
    const r = s.prompt ? 100 * s.hit / s.prompt : 0;
    html += `<tr class="row" data-id="${s.id}">
      <td class="l"><div class="t1" title="${esc(s.title)}">${esc(s.title)}</div>
        <div class="t2">${esc(s.project)} · <span class="mono">${s.id}</span></div></td>
      <td class="l" style="color:#6b7280" title="${tsFmt(s.start)}">${tsShort(s.start)}</td>
      <td class="l" style="color:#6b7280" title="${tsFmt(s.end)}">${tsShort(s.end)}</td>
      <td>${s.calls.toLocaleString()}</td>
      <td>${fmt(s.prompt)}</td>
      <td class="ctr"><div class="rate">${ring(r)}<b>${r.toFixed(1)}%</b></div></td>
      <td class="ctr">${s.credit > 0
        ? `<div class="credrow"><div class="cbar"><span style="width:${Math.max(2, 100 * s.credit / maxCredit).toFixed(1)}%"></span></div><b>${s.credit.toFixed(2)}</b></div>`
        : '<span class="zero">0.00</span>'}</td>
      <td>${s.cost > 0
        ? `<div class="credrow"><div class="cbar api"><span style="width:${Math.max(2, 100 * s.cost / maxCost).toFixed(1)}%"></span></div><b class="api">${s.cost.toFixed(2)}</b></div>`
        : '<span class="zero">0.00</span>'}</td>
      <td>${fmt(s.out)}</td>
    </tr>`;
    if (openId === s.id) {
      html += `<tr class="detail"><td colspan="9">
        <div class="dlab"><span>逐轮命中率</span><span>时间 ${tsFmt(s.start)} → ${tsFmt(s.end)}</span>
          <span>命中 ${fmt(s.hit)} / 未命中 ${fmt(s.miss)}</span><span>output ${fmt(s.out)}</span>
          <span style="color:#2f6fb3">积分 ${s.credit.toFixed(2)}</span>
          <span style="color:#c0504d">API ${s.cost.toFixed(2)} 元</span></div>
        <div class="roundwrap">${roundChart(s)}</div>
      </td></tr>`;
    }
  });
  html += '</tbody></table>';
  const host = document.getElementById('sessTable');
  host.innerHTML = html;

  host.querySelectorAll('th[data-k]').forEach(th => {
    th.onclick = () => {
      const k = th.dataset.k;
      if (k === sortKey) sortDir *= -1;
      else { sortKey = k; sortDir = (k === 'project' || k === 'start') ? 1 : -1; }
      renderTable();
    };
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
let V = null;                 // 当前视图下的聚合结果

function windowRange(){
  const all = D.byDay.map(x => x.d);
  if (!all.length) return {from: '', to: ''};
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

  const byDay = D.byDay.filter(x => inR(x.d));

  // 模型级计费属性（不随区间变），会话/模型重算都要用
  const kindOf = {};
  (D.byModel || []).forEach(x => { kindOf[x.model] = x.kind; });

  // 会话按区间内的轮次重算。cost 只累加直连模型——那才是真花出去的钱
  const sessions = [];
  D.sessions.forEach(s => {
    const rs = s.rounds.filter(r => inR(r[6]));
    if (!rs.length) return;
    let hit = 0, miss = 0, out = 0, credit = 0, costDirect = 0;
    rs.forEach(r => {
      hit += r[1]; miss += r[2]; out += r[3]; credit += r[4];
      if (kindOf[r[7]] === 'direct') costDirect += r[5];
    });
    sessions.push({
      id: s.id, title: s.title, project: s.project,
      start: rs[0][0], end: rs[rs.length - 1][0], rounds: rs,
      calls: rs.length, hit: hit, miss: miss, out: out,
      prompt: hit + miss,
      credit: Math.round(credit * 100) / 100,
      cost: costDirect
    });
  });

  // 按模型：用 modelDay 重算
  const mm = {};
  (D.modelDay || []).forEach(x => {
    if (!inR(x.d)) return;
    const o = mm[x.m] || (mm[x.m] = {model: x.m, calls: 0, hit: 0, miss: 0, out: 0, credit: 0, cost: 0});
    o.calls += x.calls; o.hit += x.hit; o.miss += x.miss;
    o.out += x.out; o.credit += x.credit; o.cost += x.cost;
  });
  const byModel = Object.keys(mm).map(k => {
    const o = mm[k];
    return {model: o.model, calls: o.calls, hit: o.hit, miss: o.miss, out: o.out,
            prompt: o.hit + o.miss, credit: o.credit, cost: o.cost,
            kind: kindOf[o.model] || 'credit'};
  }).sort((a, b) => b.prompt - a.prompt);

  const totals = {calls: 0, hit: 0, miss: 0, out: 0, credit: 0, cost: 0, costFull: 0, costDirect: 0, promptCredit: 0};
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

  V = {totals: totals, byDay: byDay, byModel: byModel, sessions: sessions};
}

function renderAll(){
  computeView();
  renderKpis();
  drawTrend();
  drawCredit();
  drawApiCost();
  drawModels();
  renderTable();
  const w = windowRange();
  document.getElementById('rangeHint').textContent = w.from ? `${w.from} ~ ${w.to}` : '';
}

document.querySelectorAll('#rangeSeg button').forEach(btn => {
  btn.onclick = () => {
    RANGE = btn.dataset.r;
    document.querySelectorAll('#rangeSeg button').forEach(b => b.classList.toggle('on', b === btn));
    renderAll();
  };
});

renderAll();
</script>
</body>
</html>
"""

if __name__ == "__main__":
    sys.exit(main())
