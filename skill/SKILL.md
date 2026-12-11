---
name: who-ate-my-rice
slug: who-ate-my-rice
version: 1.3.3
displayName: 白饭账本
summary: token 用量、缓存命中、积分花费看板：WorkBuddy / DeepSeekHarness 的本地日志一键出图，算清买积分还是直充 API 更划算。
description: token 用量、缓存命中、积分花费看板：WorkBuddy / DeepSeekHarness 的本地日志一键出图，按天、按模型、按会话拆开看，谁最吃 token 一眼看清。纯本地离线、只读不上传，顺手算清买积分还是直充 API 更划算。日志删了也能用历史快照补回，换电脑带走一个文件就接得上。只读 ~/.workbuddy/projects 与 ~/.dsh 里的会话日志，不联网、不上传，任何数据不出本机；不碰 API Key、浏览器数据和注册表，全部依赖只有 Python 标准库。Windows 轻量版 / 完整版、Linux、macOS 都有现成包，也可以装成 AI 技能（skill），让助手直接回答用量。内置价格表 7 家 22 条按官网刊例价维护。用户问「这个月用了多少 token」「缓存命中率多少」「积分都花在哪了」「买积分划算还是直接充 API」「帮我看看花费 / 用量」时使用。GitHub 开源发布，GPL-3.0 协议。
tags:
  - token-usage
  - cache-hit-rate
  - cost-analysis
  - credit-usage
  - dashboard
  - offline
  - workbuddy
  - deepseek-harness
  - data-analysis
  - data-visualization
license: GPL-3.0-or-later
homepage: https://github.com/TechOtakuMeow/who-ate-my-rice
agent_created: true
---

# 白饭账本（who-ate-my-rice）

把 WorkBuddy / DeepSeekHarness 的本地会话日志解析成一张 HTML 看板：token 总量、按天趋势、按模型分布、缓存命中率、积分消耗、直连花费。**纯本地**，请求一个都不发。

版本 **1.3.3**，与 GitHub 仓库 https://github.com/TechOtakuMeow/who-ate-my-rice 同一份代码。协议 GPL-3.0-or-later，见同目录 `LICENSE.txt`。

## 什么时候用

- 用户问自己的 token 用量、按天/按模型分布、哪个模型吃得多
- 问缓存命中率，或「为什么这么贵 / 缓存起了多少作用」
- 问积分花到哪了、直连花了多少钱
- 问「买套餐积分划算，还是直接充 API 划算」

不适用：厂商账单核对（面板算的是按刊例价的估值，不是账单）、别人机器上的数据、云端数据。

## 怎么跑

```bash
python scripts/build_dashboard.py       # Windows 用反斜杠：scripts\build_dashboard.py
```

产物和快照都写到**固定目录**，跟程序装在哪无关：

| 平台 | 位置 |
| --- | --- |
| Windows | `%USERPROFILE%\WhoAteMyRice\` |
| macOS | `~/Library/Application Support/WhoAteMyRice/` |
| Linux | `~/.local/share/who-ate-my-rice/`（尊重 `XDG_DATA_HOME`） |

产物是那个目录下的 `token_dashboard.html`，快照是同目录的 `wb_snapshot.json`。

为什么不能用临时目录：`build_dashboard.py` 会在输出目录里写 `wb_snapshot.json`——会话日志被清理或删除后，历史统计靠它补回来。临时目录随时被系统清掉，这份快照就白存了，「日志没了也能补回历史」在技能路径上等于失效。

为什么是固定目录：同一台机器上装了技能、又另外解压了发行包时，两边读写同一份快照——换目录、升级、装第二个版本都不会丢历史。老版本把快照写在安装目录，第一次跑到新位置会自动搬过去。要整体挪到别处用 `WBTD_DATA_DIR`。

拿到文件后**打开给用户看**：WorkBuddy / CodeBuddy 用 `present_files`，其它环境用你手里的文件打开方式（命令行的给出路径，有预览面板的就嵌入）。用户要留存就把路径告诉他。

脚本只需要 Python 3.11+ 标准库，不装任何依赖。没有日志时会报错并**列出查过的路径**，把这段原样转给用户，别自己猜「你可能没装 WorkBuddy」。

快速看数字（不想开页面时）：

```bash
WBTD_PRICING=scripts/pricing.toml python scripts/api_cost.py
```

## 装到别的 agent（不限 WorkBuddy）

技能的布局是通用的：`SKILL.md`（YAML 头里 `name` / `description` 是各家都认的）＋ `references/` ＋ `scripts/`。只有**安装位置**各家不同。

```bash
python install.py            # 探测本机已装的 agent，逐个问要不要装
python install.py --list     # 只看探测到哪些
python install.py --dest "~/.某agent/skills"   # 认不出时手指定
```

探测的位置：`~/.workbuddy/skills`、`~/.qclaw/skills`、`~/.claude/skills`，以及当前目录下的项目级 `.workbuddy/skills` / `.claude/skills`。

**没有技能机制的 agent（例如只跑 DeepSeekHarness 命令行）不用装技能**：直接用 `scripts/build_dashboard.py`，效果一样，只是要自己敲命令、自己看图表。

## 生成之后怎么答

**别只丢一个链接。** HTML 里的数据是结构化的，先把它读出来再用文字给结论：

```python
# HTML 里有 <script id="data" type="application/json">{...}</script>
import json, re
html = open("/tmp/wb/token_dashboard.html", encoding="utf-8").read()
D = json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>',
                         html, re.S).group(1))
```

字段都是 camelCase：

| 字段 | 内容 |
| --- | --- |
| `totals` | `calls` / `prompt` / `hit` / `miss` / `out` / `credit` / `cost` / `costFull` |
| `byDay` | 数组，每项 `{d, prompt, hit, miss, out, credit, cost, costDirect, calls}` |
| `byModel` | 数组，每项 `{model, prompt, hit, miss, out, credit, cost, kind, calls}`，`kind` 是 `credit` / `direct` |
| `sessions` | 数组，每项含 `title` / `project` / `prompt` / `credit` / `cost` / `start` / `end` |

`cost` 是**按刊例价折算的全部用量金额**（积分那部分也算在里面，代表「值多少钱」）；`costFull` 是假设完全无缓存的同一批用量；直连实付要把 `kind == "direct"` 的条目加起来。

回答至少覆盖四件事，顺序别乱：

1. **总量**：输入/输出 token、总花费、区间（近 7 天 / 30 天 / 全部）
2. **缓存**：命中 M ÷ 输入 M = 命中率；顺带说「如果没有缓存要多花多少」
3. **去向**：积分走掉的量 vs 直连实付的量，各自对应哪些模型
4. **结论**：用户问的是性价比就按下一节算

## 性价比怎么答（最容易答错的地方）

口径细节见 `references/verdicts.md`，这里只记铁律：

- **积分是套餐积分，1 积分抵 0.05 元 API 用量**——这是**抵扣价**，不是购买成本。套餐摊薄后每积分实际单价远低于 0.05 元
- 所以面板算的「积分折算 X 元」＝**这批用量值多少钱**，不是你花了多少钱
- 页面里标「元」的数字**只统计直连模型**（自有 Key 按量付费）；积分部分折算是估值
- 「积分性价比线」＝积分部分折算金额 ÷ 该部分积分消耗 × 1000（元/千积分）。买套餐的单价**低于**这条线才划算
- 腾讯云 Token Plan 的积分 ≠ WorkBuddy 积分，不可换算；厂商订阅（CodingPlan 等）不在这张表里
- 未定价的模型只统计 token，不计金额；页头有红色提示，别把它当成 0 花费

拿不准就照实说「面板算的是估值，账单要看你实付的套餐费」。

## 价格表

`scripts/pricing.toml` 是唯一价格来源，7 家 22 条，每条带出处与核对日期。**工具不联网，价格不会自己更新。**

- 想查哪条过期了：`python scripts/update_prices.py --no-scan`
- 要更新价格：把 `references/update-prices.md` 整段交给用户那个**能联网**的 agent，它按出处核对后改 `pricing.toml`
- 日志里有、价格表里没有的模型：`update_prices.py` 会按调用量列出来，是补价格的首选目标

**不要**自己联网抓价格再写进去，也不要凭印象填数字。猜一个看着合理的价，比留「未定价」更糟。

## 用户要「定时看用量」怎么办

**不要在技能里放调度脚本**——cron、定时任务的 `.py`、开机自启，一个都不放。这个项目从不留后台进程，技能包里也不会有这类文件。

正确做法是用宿主自己的定时任务：

1. 先问清三件事：多久一次（每天 / 每周）、几点、每次看哪个区间（近 7 天 / 本月）。没问清就建，等于替用户决定。
2. 用当前平台的定时任务功能建一条，任务内容写「跑一次白饭账本并把结论发给我」。
3. 建完把下次运行时间告诉用户，并说明怎么关。

为什么不用脚本自己调度：技能是说明书，调度归宿主——跨平台、用户能看见、能随时关掉，也不会留下没人管的后台进程。

## 排错

| 现象 | 原因与做法 |
| --- | --- |
| 报 `ModuleNotFoundError: tomllib` | Python < 3.11，让用户升级 |
| 找不到任何日志 | 报错里会列出查过的路径；装了 WorkBuddy 却没日志，多半是刚装还没聊过 |
| 只在 DSH 上用过 | 需读 `~/.dsh/storages/session_projcache/sessions/`；DSH 只有会话级累计，明细固定 1 轮 |
| 数字比预期少 | 会话被删或日志被清理时会少；有 `wb_snapshot.json` 的话会自动补回并标「快照」 |
| 出现「未定价」 | 价格表没这条模型，只统计 token |

## 边界

- 只读 `~/.workbuddy/projects/**/*.jsonl`、`~/.workbuddy/workbuddy.db`、`~/.dsh/storages/**`；写只写产物 HTML 和 `wb_snapshot.json`
- 不碰环境变量里的 Key、浏览器数据、SSH 密钥、注册表
- 不联网。用户问「能不能上传到云端对比」——不能，这是它的卖点

## 维护

这份技能是发布时从仓库 `src/` 装配出来的子集：`scripts/` 下四个文件（`build_dashboard.py` / `api_cost.py` / `update_prices.py` / `pricing.toml`）与仓库同源，装配清单在 `tools/build_skill_package.py` 的 `INCLUDE`。只有只读文件、不调系统命令的脚本进技能包；`launcher.py`、快捷方式那套只进 GitHub 包。装到本机用 `--install` 复制，装的就是发布过的那一版。

## 上架信息（SkillHub）

| 项 | 值 | 怎么改 |
| --- | --- | --- |
| 一级分类 | 数据分析（`data-analysis`） | 网页后台，发布接口不收这个字段 |
| 二级分类 | 数据可视化 / 报表生成 / 指标监控 | 同上 |
| 图标 | `assets/icon-512.png`（512×512，手绘原图） | 同上；**不进技能包、不进发行包**，只在网页上传时用 |
| 搜索描述 | 取自 frontmatter 的 **`description`**（平台把它存成 `summary_zh`，列表与详情都用它）；`summary` 会被单独存一份短版 | 改 frontmatter 后重新发布 |

**summary 的写法有硬约束**，不同界面截断长度不同：

| 界面 | 大约显示 | 要求 |
| --- | --- | --- |
| 小搜索框（列表/卡片） | 前 **20** 字符 | 这 20 字必须自己成句，且含最高频的搜索词 |
| 大搜索框 | 前 **120** 字符 | 平台、指标、卖点都放这里 |
| 技能详情页 | 全文 | 可以补细节，但别指望有人看到 |

当前 `description` 的前 20 字符是「token 用量、缓存命中、积分花费看板」，第 20 个字落在「看板」上，第 120 字落在「更划算。」的句号上——两处截断都不会切在词中间。改的时候照这个套路：**先写满 20 字的完整短语，再往后铺到 120，之后放开写**。

## 许可

GPL-3.0-or-later。二次分发必须随附 `LICENSE.txt` 与源码去向（https://github.com/TechOtakuMeow/who-ate-my-rice）。
