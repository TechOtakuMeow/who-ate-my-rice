# 白饭账本 · who-ate-my-rice

统计本机 AI 编程工具的 token 用量、缓存命中率、积分去向和 API 花费，一屏看清谁在吃白饭。

> **名字由来**：DeepSeek 的蓝鲸 Logo 被网友戏称「大肥鱼」。在那套民间人设里，烧 token 叫「吃白饭」，循环输出叫「偷我 token」，干活不干正事叫「吃白饭不干活」。
>
> 这个工具干的就是记账——谁吃了多少、什么时候吃的、折成钱是多少。中文叫「白饭账本」，英文 `who-ate-my-rice` 是同一件事的两种问法：一个在记账，一个在查账。

目前支持 **WorkBuddy** 和 **DeepSeekHarness（DSH）**：装了哪个读哪个，两个都装就一起统计，一个都没有会提示实际查找的路径。

> A single-file dashboard that turns your local AI coding tool session logs into token / cache-hit / credit / cost analytics. Supports WorkBuddy and DeepSeekHarness.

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

**顶部概览卡**

| 卡片 | 含义 |
|---|---|
| 积分消耗 | 走 WorkBuddy 套餐扣的积分（只看 DSH 时不显示） |
| 直连花费 | 直连 API 实付的钱（元），按 `pricing.toml` 估算 |
| 积分性价比线 | 每千积分等价多少钱，买积分低于此价才划算（只看 DSH 时不显示） |
| 缓存命中率 | 命中 input ÷ 总 input |
| input | 总输入量（M） |
| 模型调用 | 调用次数 / 会话数 |

两个工具都有数据时是 6 张，只看 DSH 时是 4 张。

**四张图表与分析**

- 按天趋势：命中 / 未命中的堆叠柱 + 命中率折线
- 每日积分消耗：柱为积分，折线为「每百万 input 花多少积分」
- 每日直连消费：柱为实付金额，折线为「每百万 input 花多少钱」
- 按模型：调用、input、命中率、积分或花费、每百万积分，带计费方式标签

**会话明细**

每行一个会话：标题、开始 / 最后对话时间、轮次、input、命中率（小圆环）、积分与 API 消费（带比例条）、output。点开可看逐轮命中率曲线。

**来源筛选**

顶部有「全部 / WorkBuddy / DSH」开关。只装了一个工具时，开关自动锁定到那一个，不显示「全部」——选它和选那个来源完全等价，纯属噪音。

只看 DSH 时，积分相关的卡片、图表和表格列会整块隐藏：DSH 走 DeepSeek 官方账号按 token 实付，不产生 WorkBuddy 积分，那几项对它没有意义。

明细表和按模型表最左侧有来源色条：**绿色 = WorkBuddy，蓝色 = DSH**。同一个模型被两个工具用过时会拆成两行，不会混在一起。

**时间筛选**

近 7 天 / 近 30 天 / 本月 / 上月 / 全部，默认本月。切换后所有卡片、图表、明细同步重算。

**数据自检**

页面底部自动核对扫描范围：列出每个扫描根、检测未统计的日志文件与重复副本，并用 WorkBuddy 自己的数据库交叉验证会话是否齐全。数字不对时先看这里。

## 快速开始

### Windows：两个版本

如果你装了 WorkBuddy，它自带 Python，**精简版是默认选择**——44 KB，下载快。

只装 DSH 的话不适用：DSH 自带的是 Node.js，没有 Python，直接用免安装版。

| 版本 | 大小 | 适合谁 |
|---|---|---|
| **精简版**（装了 WorkBuddy 就用这个） | 44 KB | 启动器会自动找到 WorkBuddy 自带的 Python |
| **免安装版**（兜底） | 10.5 MB | 自带 3.13 运行时，双击就跑，不依赖任何环境 |

两者功能完全一样，区别只在 Python 从哪来。

精简版找 Python 的顺序：WorkBuddy 自带的 → 系统 PATH 里的 → 都没有则提示去哪下载。注意 Windows 自带的 `WindowsApps\python.exe` 是应用商店占位程序，`where python` 能查到但跑不起来，所以启动器会实际执行一次 `import tomllib` 验证，不会误判。

**精简版提示找不到 Python？** 先重开一次 WorkBuddy（升级后链接可能没重建）；还不行就换免安装版，或到 [python.org/downloads](https://www.python.org/downloads/) 装 3.11+，安装时勾选 “Add python.exe to PATH”。

> 装了 DSH 但没装 WorkBuddy 的话，**DSH 帮不上忙** —— 它自带的是 Node.js（`resources/runtime/bin/node`），不是 Python。这种情况直接用免安装版最省事。

### 源码版

已经 clone 仓库的话，Windows 双击 `launch.bat`，macOS/Linux 运行 `python3 build_dashboard.py`。

### macOS / Linux

**Release 里下载可执行版，不用装 Python。** 按机器选：

| 下载 | 对应机器 |
|---|---|
| `...-linux-x86_64.tar.gz` | Linux 桌面（Ubuntu / Debian / Fedora / Arch 都行） |
| `...-macos-arm64.tar.gz` | Apple Silicon（M1 及以后） |
| `...-macos-x86_64.tar.gz` | Intel 芯片的 Mac |

```bash
tar -xzf who-ate-my-rice-*.tar.gz
./who-ate-my-rice
```

面板生成在当前目录的 `token_dashboard.html`，并自动打开浏览器。想换输出位置：`WBTD_OUT=/某个目录 ./who-ate-my-rice`。

**macOS 首次运行会被系统拦下**（提示"无法验证开发者"或"已损坏"）。这个包没有代码签名——签名要每年 99 美元的开发者账号，个人工具不值当。放行一次即可：

```bash
xattr -dr com.apple.quarantine ./who-ate-my-rice
```

系统要求：Linux 需 glibc 2.35+（Ubuntu 22.04 / Debian 12 起），macOS 需 12+。

打包版读 `当前目录/archive/` 当归档，源码版读的是 `../archive/`；路径对不上就用 `WBTD_EXTRA_ROOTS` 指过去。

也可以从源码跑（需要 Python 3.11+）：

```bash
python3 build_dashboard.py
```

### 命令行

```bash
python build_dashboard.py          # 生成面板
python api_cost.py                 # 只在终端输出花费明细，不出 HTML
python update_prices.py            # 检查价格表是否该更新了
```

只依赖 Python 3.11+ 标准库，无需 pip 安装任何东西。

> 为什么是 3.11：读价格表用的 `tomllib` 从 3.11 才进标准库。低于这个版本会直接报 `ModuleNotFoundError`。

## 数据从哪来

先扫 WorkBuddy 的实时日志和归档目录，逐行找带 `usage` 字段的记录；DSH 的数据在另一处，单独读取（见下一节）。

| 位置 | 说明 |
|---|---|
| `~/.workbuddy/projects/<项目>/<会话>.jsonl` | WorkBuddy 的实时日志 |
| `<本项目目录>/archive/<批次>/<会话>.jsonl` | 你自己归档的历史日志 |

```json
{"type":"message","providerData":{"model":"deepseek-v4.1-flash",
 "usage":{"prompt_tokens":53248,"prompt_cache_hit_tokens":5611,
          "completion_tokens":227,"credit":0.16}}}
```

会话标题取自日志里的 `ai-title` 记录（`aiTitle` 字段），也就是左侧栏显示的名字。

**同一个会话只算一次。** 判断依据是日志内容里的 `sessionId`，不是文件名——所以复制一份改个名字也不会重复计数。多份并存时优先级：实时目录 > 归档目录 → 文件名与会话 id 一致 > 改过名 → 修改时间新的优先。

日志放在别处怎么办？用环境变量指定：

```bash
WBTD_EXTRA_ROOTS="D:\备份\wb日志;E:\另一个位置" python build_dashboard.py
```

**不修改、不上传任何日志**，只读。

### DeepSeekHarness（DSH）

本机装了 DSH 的话，它的用量会自动并入同一张面板，明细表里用**蓝色色条**标出来（绿色是 WorkBuddy）。

数据来自 `~/.dsh/storages/session_projcache/sessions/session-*.json` —— DSH 的会话投影缓存，未压缩，直接读。没有这个目录就跳过，不影响 WorkBuddy 部分。

三点要知道：

- **只有会话级累计。** 缓存里是 `tokenUsage.totals` 一个总数，没有逐轮记录。所以 DSH 会话在明细表里固定显示 1 轮，点开看不到逐轮曲线。
- **模型取最后一次。** 一个会话里换过模型，全部 token 都会算到最后一个模型头上。
- **按直连计费。** DSH 走 DeepSeek 官方账号按 token 实付，不涉及 WorkBuddy 积分，所以归入「直连」，金额按 `pricing.toml` 里的 DeepSeek 价格估算。

原始记录 `session.v4.jsonl.zstd` 是 zstd 压缩的，Python 3.13 标准库解不了（3.14 才有 `compression.zstd`），所以没碰它——缓存里已经有同样的数字。

## 数字对不上怎么办

面板底部有一块「数据自检」，它自己会去核对三件事，不需要你说明改过什么：

| 检查项 | 发现问题时的含义 | 怎么修 |
|---|---|---|
| 扫描根 | 某个根标 ✗ 不存在 | 检查 `~/.workbuddy/projects` 是否真的在那个位置 |
| 未统计的日志 | 磁盘上有会话日志，但不在扫描形状上 | 移到 `archive/<批次名>/<原文件名>.jsonl` |
| 重复副本 | 同一会话存在多份 | 不影响数字（已去重），可删掉多余的 |
| 数据库校验 | WorkBuddy 记录里有、但找不到日志的会话 | 见下 |

**「数据库校验」是最硬的一条**：它读 `~/.workbuddy/workbuddy.db` 里的会话列表，逐个比对日志是否找到。如果它报了某个会话名，说明那个会话的用量确实没算进来。此时按顺序排查：

1. 日志是不是被移到了 `~/.workbuddy/projects` 和项目 `archive/` 之外？→ 用 `WBTD_EXTRA_ROOTS` 指过去
2. 日志后缀是不是被改成了 `.bak` / `.json`？→ 改回 `.jsonl`
3. 是不是放在了 `archive/` 根目录下（少一层批次目录）？→ 套一层目录
4. 确实删掉了？→ 那部分数据无法恢复，属正常

命令行运行时同样会打印自检结果：

```bash
python build_dashboard.py
#   扫描根 ✓  C:\Users\you\.workbuddy\projects  (38 个文件)
#   扫描根 ✓  D:\...\archive  (1 个文件)
#   数据库校验 ✓  48 个会话 / 未删除 20 个，日志齐全
#   自检 ✓ 无遗漏、无重复
```

## 在 WorkBuddy 里删除或归档会话，会影响统计吗

**归档：不影响。** WorkBuddy 的归档只是在数据库里改个状态，日志文件原地不动，统计照旧。

**删除：文件通常还在，统计仍会算。** WorkBuddy 用的是软删除（`deleted_at` 标记），日志一般保留。这部分 token 是真花掉的，删掉会话不代表没消耗，所以面板仍然计入——从账单角度这是对的。

**例外：** 如果 WorkBuddy 后续清理了已删除会话的日志文件，那部分数据就找不回来了。自检不会把这种情况报成错误（已删除会话本就允许没有日志）。

## 计费口径（重要）

这里有两层完全不同的东西，先分清，否则很容易把数字看错。

**第一层：WorkBuddy 怎么扣你**

| 类型 | 标签 | 说明 |
|---|---|---|
| 积分 | 🟦 蓝 | 走 WorkBuddy 套餐，扣 **WorkBuddy 积分**，不产生现金支出 |
| 直连 | 🟥 红 | 用你自己的 API Key 按 token 实付，**不扣 WorkBuddy 积分** |
| 免费 | ⬜ 灰 | 平台免费额度，两者都不计 |

**第二层：模型厂商怎么收钱**

| 方式 | 说明 | 本工具怎么处理 |
|---|---|---|
| 按量付费 | 按 token 计价，元/百万 token | ✅ 记进 `pricing.toml`，可算金额 |
| 厂商订阅 | 包月（CodingPlan 等），不按 token | ❌ 折算不出单价，不统计 |
| 厂商积分 | 各家自己的积分 / 充值赠送体系 | ❌ 汇率各不相同，不换算 |

`pricing.toml` 里存的**只有第一列的 API 刊例价**（元/百万 token），跟任何厂商的积分体系都没关系。

> **本项目说的「积分」，只指 WorkBuddy 积分。** 智谱、Kimi、MiniMax 等也有自己的积分和套餐，1 积分值多少钱、能不能跨模型用，各是各的，和 WorkBuddy 无关。别把 `[plan] credit_price_cny = 0.05` 当成厂商积分的汇率——那是 WorkBuddy 套餐的抵扣价，只对 WorkBuddy 扣的积分有效。

判定方式是看该模型的日志里 `credit` 累加值：大于 0 归积分，等于 0 且名字含 `free` 归免费，否则归直连。

页面上**凡是标「元」的都只统计直连模型**，按 `pricing.toml` 的 API 刊例价估算。走按量付费时这就是实付；走厂商订阅或赠送额度时，这只是**等价价值**，不是账单。

### 积分性价比线怎么算

```
平衡点（元/千积分）= 积分部分折算金额 ÷ 该部分积分消耗 × 1000
```

腾讯云 Token Plan 文档确认：WorkBuddy 积分的抵扣价与各家 API 刊例价一致，所以这个比值相当稳定，可直接拿来比价：

- 低于这个价买积分 → 比直连划算
- 高于这个价 → 直接调 API 更省

## 价格表（pricing.toml）

**单价全部在 `pricing.toml` 里，代码里没有写死任何厂商价。** 加一个模型、改一次价格，都不用碰 Python。

开箱收录六家官方渠道（2026-12-04 核对官网价目页）：

| 厂商 | 收录模型 |
|---|---|
| DeepSeek | `deepseek-flash`、`deepseek-pro`（唯一分时计价：工作日高峰全价，其余半价） |
| 智谱 | `glm-5.4`、`glm-5.3`、`glm-5.3-flash`、`glm-5.3-flashx`、`glm-5.2` |
| 月之暗面 | `kimi-k3.1-pro`、`kimi-k3`、`kimi-k2.7-code` |
| MiniMax | `minimax-m4`、`minimax-m3.1-flash`、`minimax-m3` |
| 小米 MiMo | `mimo-v2.6-pro`、`mimo-v2.6-flash`、`mimo-v2.6-pro-ultraspeed` |
| 阶跃星辰 | `step-5` |
| 腾讯混元 | `hy4`、`hy4-flash`、`hy3` |
| 免费额度 | 名字里带 `free` 的一律按 0 计 |

还有三个型号查不到官方价，留白处理（只统计 token）：`kimi-k3-2`、`kimi-k2.8-preview`、`space-bunny`。

小众厂商、第三方中转、自建服务都没收录——这类价格因人而异（中转加价、汇率、充值折扣），写死反而误导。**你自己补一条就行**，一分钟的事。

### 加一个模型的完整步骤

1. 打开 `pricing.toml`，复制文件末尾那段的模板；
2. `match` 填日志里出现的模型名，用 `*` 兜住前缀和后缀；
3. 单价按官网或你的账单填，`updated` 写核对当天；
4. 保存后重跑 `python build_dashboard.py`，立刻生效。

```toml
[models."my-vendor-model"]
match = ["*my-model*"]
vendor = "myvendor"
currency = "CNY"
input = 2.0        # 未命中缓存的输入单价
cache_hit = 0.2    # 命中缓存；厂商不做缓存就和 input 写一样
output = 8.0
updated = "2026-12-04"
source = "https://厂商定价页"
```

**第三方中转要注意**：日志里的模型名往往带前缀（`openai/gpt-4o`、`azure/gpt-4o`、`xxx-claude-sonnet`），把前缀一起写进 `match`（`["*gpt-4o*"]`）才匹配得上。中转价按你实际被扣的钱填，估出来才对得上账。

**匹配顺序是个坑**：从上往下试，先命中先用。所以 `glm-5.3-flashx` 必须排在 `glm-5.3-flash` 前面、`glm-5.3-flash` 必须排在 `glm-5.3` 前面，否则会被笼统的规则抢走、按贵的那档计价。文件里已经按这个顺序排好了，你加新条目时留意一下。

### 认不出来的模型会怎样

显示「未定价」：只统计 token，不计金额，页脚提示「⚠ N 次调用未定价」。

**宁可空着，也不猜。** 猜一个看着合理的数，比不给更糟——用户以为算清了，其实账是错的。

想知道该补哪几个，跑：

```bash
python update_prices.py
```

它会扫本地日志，把「有调用但没价」的模型按调用量列出来，顺带检查每条价格的核对日期（超过 90 天提醒复查）。

### 积分、套餐和钱是什么关系

WorkBuddy 里扣的是积分，不是钱。这两者的换算，腾讯云 Token Plan 的文档写得很清楚：

**20 积分 = 1 元，即 1 积分 = 0.05 元**，而且**积分抵扣价与各家 API 刊例价一致**（例：Hy4 flash 扣 10 积分/百万输入 = 0.5 元，官网 API 价也是 0.5 元）。

所以：

- 同一模型，走套餐扣的积分折成钱，和走 API 直付的钱，单价是同一个数；
- 面板里的「积分消耗 × 0.05」≈ 这批调用在套餐口径下值多少钱；
- 面板里的「直连花费」是只统计直连模型的估算，两者覆盖的调用不同，不能直接相加。

`pricing.toml` 的 `[plan]` 段记了 `credit_price_cny = 0.05`，改套餐价时一并改。**这个汇率只对 WorkBuddy 扣的积分有效**，别拿去换算厂商自己的积分——智谱、Kimi、MiniMax 各有一套，汇率、有效期、适用范围都不同，互不通用。

**CodingPlan**（腾讯云、智谱、Kimi 的编程订阅）是包月套餐，按月计费、不按 token，无法折算成单价，所以不在这张表里。

**订阅套餐有个坑**：Token Plan 明确写着"严禁 API 调用"，只能用在 AI 工具里。拿套餐 Key 写脚本批量跑，账号会被封。这一点跟"按量 API"是两回事。

### 价格会过期，怎么办

`update_prices.py` 列出每条价格距今多少天、单价多少、出处在哪，方便你隔一阵子核对一遍。

**这个脚本不联网**——各家价目页结构不一样，自动抓取容易悄悄抓错，不如人工看一眼。所以这个工具的网络行为是：**零**。日志在本机、价格在本机、HTML 也在本机。

## 常见问题

**生成的表格是空的？**
先看页面底部的「数据自检」，它会告诉你是扫描根不对、还是文件位置不对。常见原因是 `~/.workbuddy/projects` 下没有 `.jsonl`，或日志里缺 `usage` 字段（WorkBuddy 版本差异导致字段名变化，可对照 `parse_usage()` 调整）。

**数字比 WorkBuddy 官方显示的少？**
先看「数据自检」里的数据库校验。如果报了具体会话名，按 [数字对不上怎么办](#数字对不上怎么办) 逐步排查。如果自检全绿，那说明差异来自口径：官方界面可能按套餐结算，本工具是按日志里逐条 `credit` 累加。

**积分列显示 `—`？**
该模型是直连或免费计费，本来就不扣积分。

**性价比线每个时间区间数值不一样？**
正常。不同区间的模型构成、命中率不同，折算出的均价会小幅波动（一般在 ±5% 内）。

**数据会外泄吗？**
不会。脚本只读本地日志，产物是一个本地 HTML，没有任何网络请求。

## 目录结构

```
build_dashboard.py   主脚本：扫描日志 → 聚合 → 生成 HTML
pricing.toml         价格表：单价、汇率、模型匹配规则（可自行增删）
update_prices.py     价格体检：提示哪条该复查了（不联网）
api_cost.py          命令行版：只在终端打印花费明细
launcher.py          刷新 + 打开浏览器（被 launch.bat 调用）
launch.bat           Windows 双击入口
wb_entry.py          打包产物入口（Linux / macOS，由 build.spec 使用）
build.spec           PyInstaller 配置：单文件可执行程序
make_icon.py         生成图标（可选）
docs/                README 用的截图
.github/workflows/   自动构建 Linux / macOS 发行包
../archive/          历史会话日志归档（不在仓库内，见「数据从哪来」）
```

## License

MIT
