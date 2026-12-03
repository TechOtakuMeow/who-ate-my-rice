# Token 用量面板 · WorkBuddy

把 WorkBuddy 本地会话日志变成一张可视化的用量看板：token 消耗、缓存命中率、积分去向、API 花费，一屏看清。

> A single-file dashboard that turns your local WorkBuddy session logs into token / cache-hit / credit / cost analytics.

![预览：顶部概览与按天趋势](docs/preview.png)

<sub>截图使用虚构的演示数据。上半部分是 6 张概览卡与按天趋势，页面下方还有每日积分、每日直连消费、按模型统计和会话明细。</sub>

---

## 它解决什么问题

WorkBuddy 每次模型调用都会在本地日志里留下 usage 记录（输入、缓存命中、输出、积分）。这些数据散在几十个 `.jsonl` 文件里，官方界面只给你一个累计积分数字，看不到：

- 哪些会话最烧 token
- 缓存命中率到底多少、哪几天掉下来了
- 积分花在哪个模型上
- 如果改走 API 直连，这些用量值多少钱

这个工具把这些都算出来，生成一个**单文件 HTML**，双击就能看，不联网、不上传任何数据。

## 功能

**顶部 6 张概览卡**

| 卡片 | 含义 |
|---|---|
| 积分消耗 | 走 WorkBuddy 套餐扣的积分 |
| 直连花费 | 走 DeepSeek 开放平台实付的钱（元） |
| 积分性价比线 | 每千积分等价多少钱，买积分低于此价才划算 |
| 缓存命中率 | 命中 input ÷ 总 input |
| input | 总输入量（M） |
| 模型调用 | 调用次数 / 会话数 |

**四张图表与分析**

- 按天趋势：命中 / 未命中的堆叠柱 + 命中率折线
- 每日积分消耗：柱为积分，折线为「每百万 input 花多少积分」
- 每日直连消费：柱为实付金额，折线为「每百万 input 花多少钱」
- 按模型：调用、input、命中率、积分或花费、每百万积分，带计费方式标签

**会话明细**

每行一个会话：标题、开始 / 最后对话时间、轮次、input、命中率（小圆环）、积分与 API 消费（带比例条）、output。点开可看逐轮命中率曲线。

**时间筛选**

近 7 天 / 近 30 天 / 本月 / 上月 / 全部，默认本月。切换后所有卡片、图表、明细同步重算。

## 快速开始

### Windows（推荐）

1. 把整个目录放到任意位置
2. 双击 `launch.bat`

它会自动找到 WorkBuddy 自带的 Python，重新扫描日志、生成 `token_dashboard.html` 并打开浏览器。想再刷新数据，再双击一次即可。

### 命令行

```bash
python build_dashboard.py          # 生成面板
python api_cost.py                 # 只在终端输出花费明细，不出 HTML
```

只依赖 Python 3.8+ 标准库，无需 pip 安装任何东西。

## 数据从哪来

读取 `~/.workbuddy/projects/<项目>/<会话>.jsonl`，逐行找带 `usage` 字段的记录：

```json
{"type":"message","providerData":{"model":"deepseek-v4.1-flash",
 "usage":{"prompt_tokens":53248,"prompt_cache_hit_tokens":5611,
          "completion_tokens":227,"credit":0.16}}}
```

会话标题取自日志里的 `ai-title` 记录（`aiTitle` 字段），也就是左侧栏显示的名字。

**不修改、不上传任何日志**，只读。

## 计费口径（重要）

WorkBuddy 里存在两类模型，务必分清：

| 类型 | 标签 | 说明 |
|---|---|---|
| 积分 | 🟦 蓝 | 走 WorkBuddy 套餐，扣积分，不产生现金支出 |
| 直连 | 🟥 红 | 走 DeepSeek 开放平台，按 token 实付，**不扣积分** |
| 免费 | ⬜ 灰 | 平台免费额度，两者都不计 |

判定方式是看该模型的日志里 `credit` 累加值：大于 0 归积分，等于 0 且名字含 `free` 归免费，否则归直连。

页面上**凡是标「元」的都只统计直连模型，是真花掉的钱**；积分部分的折算金额只用来横向比性价比，不是账单。

### 积分性价比线怎么算

```
平衡点（元/千积分）= 积分部分折算金额 ÷ 该部分积分消耗 × 1000
```

实测结论：WorkBuddy 的积分与 DeepSeek API 价**严格等比**——缓存命中、高峰时段都同步跟随。所以这个比值相当稳定，可直接拿来比价：

- 低于这个价买积分 → 比直连划算
- 高于这个价 → 直接调 API 更省

## 更新 API 价格

价格表写死在 `build_dashboard.py` 顶部的 `API_PRICES`，按 [DeepSeek 官方定价页](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/) 维护：

```python
API_PRICES = {
    "flash": {
        "peak": {"hit": 0.04, "miss": 2.0, "out": 8.0},   # 元 / 百万 token
        "off":  {"hit": 0.02, "miss": 1.0, "out": 4.0},
    },
    "pro": { ... },
}
```

高峰时段固定为北京时间的工作日 9:00-12:00、14:00-18:00，其余按空闲价（官方规则）。法定节假日未单独处理，如需精确可自行加表。

`api_cost.py` 直接引用同一份表，改一处两边同步。

## 常见问题

**生成的表格是空的？**
确认 `~/.workbuddy/projects` 下确实有 `.jsonl` 文件，且文件里存在 `usage` 字段。WorkBuddy 版本差异可能导致字段名不同，可打开日志对照 `parse_usage()` 调整。

**积分列显示 `—`？**
该模型是直连或免费计费，本来就不扣积分。

**性价比线每个时间区间数值不一样？**
正常。不同区间的模型构成、命中率不同，折算出的均价会小幅波动（一般在 ±5% 内）。

**数据会外泄吗？**
不会。脚本只读本地日志，产物是一个本地 HTML，没有任何网络请求。

## 目录结构

```
build_dashboard.py   主脚本：扫描日志 → 聚合 → 生成 HTML
api_cost.py          命令行版：只在终端打印花费明细
launcher.py          刷新 + 打开浏览器（被 launch.bat 调用）
launch.bat           Windows 双击入口
make_icon.py         生成图标（可选）
```

## License

MIT
