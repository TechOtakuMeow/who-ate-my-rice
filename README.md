# 白饭账本 · who-ate-my-rice

统计本机 AI 编程工具的 token 用量、缓存命中率、积分去向和 API 花费，一屏看清谁在吃白饭。

读取 **WorkBuddy** 与 **DeepSeekHarness（DSH）** 的本地日志，生成一个单文件 HTML——双击就能看，不联网、不上传。

> A single-file dashboard that turns your local AI coding tool session logs into token / cache-hit / credit / cost analytics. Supports WorkBuddy and DeepSeekHarness.

![预览：顶部概览与按天趋势](docs/preview.png)

<sub>截图使用虚构的演示数据。当前版本 **v1.2.2**，更新日志见 [Releases](https://github.com/TechOtakuMeow/who-ate-my-rice/releases)。</sub>

---

## 🍚 它解决什么问题

WorkBuddy 和 DSH 每次调用都在本地日志里留下用量记录，但散在几十个文件里，工具自己的界面只给一个总数。看不到：

- 哪些会话最烧 token
- 缓存命中率多少、哪几天掉下来了
- 用量集中在哪个模型
- WorkBuddy：这些积分如果改走 API 直连，值多少钱
- DSH：按 token 实付的钱，拆到天、模型、会话是多少

本工具把这些算成一张表。只装一个也能用——只装 WorkBuddy 就只统计它，只装 DSH 则积分相关的内容整块隐去。

## ✨ 功能

**概览卡**（两个工具都有数据时 6 张，只看 DSH 时 4 张）

| 卡片 | 含义 |
| --- | --- |
| 积分消耗 | WorkBuddy 套餐扣的积分（只看 DSH 时不显示） |
| 直连花费 | 直连 API 实付的钱（元），按 `pricing.toml` 估算 |
| 积分性价比线 | 每千积分等价多少钱，买积分低于此价才划算（只看 DSH 时不显示） |
| 缓存命中率 | 命中 input ÷ 总 input |
| input token | 总输入量（M），附未命中与 output |
| 月消耗预测 | 区间内日均用量放大到 30 天（积分或元） |

**四张图表**

- 按天趋势：命中 / 未命中的堆叠柱 + 命中率折线
- 每日积分：柱为积分，折线为「每百万 input 花多少积分」
- 每日直连消费：柱为实付金额，折线为「每百万 input 花多少钱」
- 按模型：调用、input、命中率、积分或花费、模型性价比；同一模型被两个工具用过会拆两行，模型名后带 `WB` / `DSH` 小标签

**会话明细**：一行一个会话，点开看逐轮命中率曲线。

**筛选**：来源（全部 / WorkBuddy / DSH）与时间（近 7 天 / 近 30 天 / 本月 / 上月 / 全部），默认本月，切换后卡片、图表、明细同步重算。只装一个工具时来源开关自动锁定到那一个；只看 DSH 时积分相关的卡片、图表和表格列整块隐藏。明细表与按模型表用左侧色条区分来源：绿色 WorkBuddy，蓝色 DSH。

**数据自检**：页面底部核对扫描根、未统计的日志、重复副本，并与 WorkBuddy 数据库交叉验证（只装 DSH 时跳过）。数字不对先看这里。

## 🚀 快速开始

**安装包都在 [Releases 页面](https://github.com/TechOtakuMeow/who-ate-my-rice/releases/latest) 下载**，按下面的表挑一个。

### Windows：两个版本

装了 WorkBuddy 或 DeepSeekHarness 任意一个，**轻量版是默认选择**——157 KB，下载快。

| 版本 | 文件名 | 大小 | 适合谁 |
|---|---|---|---|
| **轻量版**（装了 WB 或 DSH 就用这个） | `...-windows-x64-lite.zip` | 157 KB | 启动器自动找 WorkBuddy / DeepSeekHarness 自带的 Python |
| **完整版**（兜底） | `...-windows-x64-full.zip` | 10.5 MB | 自带 3.13 运行时，双击就跑，不依赖任何环境 |

两者功能完全一样，区别只在 Python 从哪来：**轻量版**用你机器上已有的那份（WorkBuddy / DSH 自带，或系统装的），**完整版**自带一份，跟机器上装没装无关。

拿不准选哪个：**装了 WorkBuddy 或 DSH 就先用轻量版**（157 KB，几秒下完）；跑不起来、或者两个都没装，换完整版，一定能用。

### 解压后怎么开始

解压出来的文件夹里文件不少，认准前两个就行：

| 文件 | 干什么 |
|---|---|
| `0-使用说明.txt` | 看不明白时先翻它 |
| `1-双击启动.bat` | **入口**。双击，一两秒内浏览器会打开面板 |
| `2-创建桌面快捷方式.bat` | 双击一次，桌面上出现「白饭账本」，以后直接点它 |
| `3-装进AI助手.bat` | 把技能装进你本机的 AI 助手（WorkBuddy / QClaw / Claude Code 等），之后能直接问它用量 |
| `.py` 那些 | 程序本体，双击没反应是正常的，别管它们 |

**推荐用法**：先双击 `1` 跑通，再双击 `2` 在桌面放个图标。之后每天点桌面那个就行，不用再进文件夹。

快捷方式只能由第 2 步现场生成——Windows 的 `.lnk` 里存的是绝对路径，解压到哪个目录事先不知道，提前做好换个位置就失效。所以第 2 步是在你的机器上按当前实际位置生成，指哪打哪。

文件夹以后挪了地方，桌面图标会失效，回到新位置重新双击一次 `2` 即可。

### 让 agent 自己装（任何平台）

Windows 包里已经带了技能（`skill/` 目录），直接双击 `3-装进AI助手.bat` 就行。不解压、或者用的是别的平台，两条路都行：

| 从哪装 | 怎么装 |
|---|---|
| **GitHub** | 下 Release 里的 `...-skill-X.Y.Z.zip`（或直接拿仓库 `skill/` 目录），丢给 AI 助手说「装这个技能」 |
| **SkillHub** | 打开[白饭账本](https://skillhub.cn/skills/who-ate-my-rice)，或命令行 `skillhub install who-ate-my-rice` |

装完直接问它「这个月用了多少 token」「缓存命中率多少」「买积分划算还是充 API」，它会自己跑出面板给你看。


### 点了没反应 / 提示找不到 Python

轻量版不带 Python，靠找机器上已有的那份。展开看它到底在找什么、哪些情况会失效。

<details>
<summary>🔧 查找顺序与常见故障（点开）</summary>

**按下面的顺序找，每一级都实际跑一次 `import tomllib` 验证，不只看文件在不在：**

1. 包内自带的 `python\`（完整版才有）
2. **WorkBuddy 自带的**：先读 `~\.workbuddy\binaries\python\versions\current`（一个记录当前版本号的文本文件），再按版本号从新到旧兜底
3. **DeepSeekHarness 已复制出来的运行时**：`~\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe`（DSH 0.2.2 实测 Python 3.12.14；设了 `DSH_HOME` 则跟着走）
4. **DSH 安装目录里的原始运行时**：从注册表卸载项取 `InstallLocation`，再看 `<安装目录>\resources\runtime\primary-runtime\dependencies\python`——这是 DSH 还没把运行时复制出来时的兜底
5. 系统 `PATH` 里的 `python`
6. 任意一个能跑起来的 `python`：只用来启动 `launcher.py`，由它再按上面顺序重新解析

为什么要实跑验证：Windows 的 `WindowsApps\python.exe` 是应用商店占位程序，`where python` 能查到却跑不起来；WorkBuddy 升级后旧版本目录、DSH 升级后旧运行时树也都可能留着半截。

**升级 / 卸载会影响吗**

| 情况                      | 结果                                                         |
| ----------------------- | ---------------------------------------------------------- |
| WorkBuddy 升级            | `current` 指向新版本，旧目录被删也不影响；每次启动都重新探测，升级后重开一次客户端即可           |
| WorkBuddy 卸载            | `~\.workbuddy` 被清掉就自动落到 DSH；只留空壳也会被验证挡掉                    |
| DSH 升级                  | 运行时树会按新的 `runtime.json` 重新复制，路径不变；复制期间旧树仍可用                |
| DSH 卸载                  | 官方卸载**保留** `~\.dsh`，所以那份 Python 还在，白饭账本照常能跑（只是不再随 DSH 更新）  |
| 两个都卸了                   | 只要没手动清 `~\.dsh`，仍能找到那份 Python；清掉后才需要系统 Python 或完整版        |
| 只装 DSH 且从没读写过 Office 文件 | 运行时还没生成 → 走第 4 步找安装目录里的原件；万一也失败，按提示在 DSH 里读写一次 docx / xlsx |

**还是提示找不到 Python？** 按提示里给出的诊断走（它会说清楚是「WorkBuddy 装了但解释器跑不起来」还是「DSH 装了但运行时没生成」），或者直接换完整版，永远不依赖环境。

</details>

<details>
<summary>⌨️ 源码版（直接跑 .py）</summary>

已经 clone 仓库的话，Windows 双击 `tools\launch.bat`，macOS/Linux 运行 `python3 src/build_dashboard.py`。

</details>

<details>
<summary>🍎 macOS / Linux</summary>

从 [Releases](https://github.com/TechOtakuMeow/who-ate-my-rice/releases/latest) 下载可执行版，不用装 Python。按机器选：

| 下载                        | 对应机器                                         |
| ------------------------- | -------------------------------------------- |
| `...-linux-x86_64.tar.gz` | Linux 桌面（Ubuntu / Debian / Fedora / Arch 都行） |
| `...-macos-arm64.tar.gz`  | Apple Silicon（M1 及以后）                        |
| `...-macos-x86_64.tar.gz` | Intel 芯片的 Mac                                |

```bash
tar -xzf who-ate-my-rice-*.tar.gz
./who-ate-my-rice
```

面板和快照都写到固定目录，不落在程序所在目录：

| 平台 | 位置 |
| --- | --- |
| Windows | `%USERPROFILE%\WhoAteMyRice\` |
| macOS | `~/Library/Application Support/WhoAteMyRice/` |
| Linux | `~/.local/share/who-ate-my-rice/`（尊重 `XDG_DATA_HOME`） |

运行完会自动打开 `token_dashboard.html`。想换输出位置：`WBTD_OUT=/某个目录 ./who-ate-my-rice`，想整体挪数据目录：`WBTD_DATA_DIR`。

**macOS 首次运行会被系统拦下**（提示"无法验证开发者"或"已损坏"）。这个包没有代码签名——签名要每年 99 美元的开发者账号，作者很穷买不起。放行一次即可：

```bash
xattr -dr com.apple.quarantine ./who-ate-my-rice
```

系统要求：Linux 需 glibc 2.35+（Ubuntu 22.04 / Debian 12 起）；macOS 包在 macOS 15 上构建，更早的系统没实测过，万一打不开就用源码版跑。

打包版读 `当前目录/archive/` 当归档，源码版读的是 `../archive/`；路径对不上就用 `WBTD_EXTRA_ROOTS` 指过去。

也可以从源码跑（需要 Python 3.11+）：

```bash
python3 src/build_dashboard.py
```

</details>

<details>
<summary>⌨️ 命令行模式</summary>

```bash
python src/build_dashboard.py          # 生成面板
python src/api_cost.py                 # 只在终端输出花费明细，不出 HTML
python src/update_prices.py            # 检查价格表是否该更新了
```

只依赖 Python 3.11+ 标准库，无需 pip 安装任何东西。

> 为什么是 3.11：读价格表用的 `tomllib` 从 3.11 才进标准库。低于这个版本会直接报 `ModuleNotFoundError`。

</details>

## 🔌 数据从哪来

两个来源各自独立扫描，最后合并成一张表：WorkBuddy 走实时日志和归档目录（下表），DSH 在另一处单独读取（见下一节）。只装一个就只扫一个。

| 位置                                      | 说明              |
| --------------------------------------- | --------------- |
| `~/.workbuddy/projects/<项目>/<会话>.jsonl` | WorkBuddy 的实时日志 |
| `<本项目目录>/archive/<批次>/<会话>.jsonl`       | 你自己归档的历史日志      |

```json
{"type":"message","sessionId":"abc123","timestamp":1796345000000,
 "providerData":{"model":"deepseek-v4.1-flash",
  "rawUsage":{"prompt_cache_hit_tokens":5611,"prompt_cache_miss_tokens":47637,
              "prompt_cache_write_tokens":0,"completion_tokens":227,"credit":0.16}}}
```

统计口径只看 `providerData.rawUsage` 里的 `prompt_cache_hit_tokens` + `prompt_cache_miss_tokens`（合起来是 input），不看 `prompt_tokens`——早期日志该字段缺失或口径不一致，用 hit + miss 才自洽。

会话标题取自日志里的 `ai-title` 记录（`aiTitle` 字段），也就是左侧栏显示的名字。

**同一个会话只算一次。** 判断依据是日志内容里的 `sessionId`，不是文件名——所以复制一份改个名字也不会重复计数。多份并存时优先级：实时目录 > 归档目录 → 文件名与会话 id 一致 > 改过名 → 修改时间新的优先。

日志放在别处怎么办？用环境变量指定：

```bash
WBTD_EXTRA_ROOTS="D:\备份\wb日志;E:\另一个位置" python src/build_dashboard.py
```

**不修改、不上传任何日志**，只读。

<details>
<summary>🧭 DeepSeekHarness（DSH）</summary>

本机装了 DSH 的话，它的用量会自动并入同一张面板，明细表里用**蓝色色条 + 淡蓝底色**标出来（绿条绿底是 WorkBuddy）。

数据来自 `~/.dsh/storages/session_projcache/sessions/session-*.json` —— DSH 的会话投影缓存，未压缩，直接读。没有这个目录就跳过，不影响 WorkBuddy 部分。

三点要知道：

- **只有会话级累计。** 缓存里是 `tokenUsage.totals` 一个总数，没有逐轮记录。所以 DSH 会话在明细表里固定显示 1 轮，点开看不到逐轮曲线。
- **模型取最后一次。** 一个会话里换过模型，全部 token 都会算到最后一个模型头上。
- **按直连计费。** DSH 走 DeepSeek 官方账号按 token 实付，不涉及 WorkBuddy 积分，所以归入「直连」，金额按 `pricing.toml` 里的 DeepSeek 价格估算。

原始记录 `session.v4.jsonl.zstd` 是 zstd 压缩的，Python 3.13 标准库解不了（3.14 才有 `compression.zstd`），所以没碰它——缓存里已经有同样的数字。

</details>

<details>
<summary>🗂️ 日志没了怎么办（历史快照）</summary>

日志不是永久数据：WorkBuddy 删除会话时会连日志一起清掉，清理软件可能扫走，你也可能手动删。一旦日志消失，那段时间的统计就再也算不出来了。

所以工具每次运行都会把**解析结果**存一份到 `wb_snapshot.json`（和面板放在同一目录），只存每轮的 token、积分、日期和模型，不存原始日志——体积大约是原始日志的百分之一。金额不存，每次按当前价格表重算，改了单价之后历史金额会跟着变。

同一个文件还兼作**解析缓存**：它记着每个日志文件的大小和修改时间，下次运行只要没变过，就直接复用上次的解析结果，不再重读那个文件。日志攒得越多，这一步省下的时间越明显。

- 某个会话的日志没了，面板仍然显示它的数据，并在会话名旁边标一个「快照」
- 有日志的会话永远以实时数据为准，快照只是兜底，不会覆盖新数据
- 换电脑时把这个文件一起带走，历史统计就接得上
- 想放到别处：`WBTD_SNAPSHOT=路径`

</details>

<details>
<summary>🔍 数字对不上怎么办</summary>

面板底部有一块「数据自检」，它自己会去核对三件事，不需要你说明改过什么：

| 检查项    | 发现问题时的含义                 | 怎么修                                  |
| ------ | ------------------------ | ------------------------------------ |
| 扫描根    | 某个根标 ✗ 不存在               | 检查 `~/.workbuddy/projects` 是否真的在那个位置 |
| 未统计的日志 | 磁盘上有会话日志，但不在扫描形状上        | 移到 `archive/<批次名>/<原文件名>.jsonl`      |
| 重复副本   | 同一会话存在多份                 | 不影响数字（已去重），可删掉多余的                    |
| 数据库校验  | WorkBuddy 记录里有、但找不到日志的会话 | 见下                                   |

> 只用 DSH 的话，「数据库校验」这一项不适用（那是 WorkBuddy 自己的库），DSH 只看扫描根和重复副本两项。

**「数据库校验」是最硬的一条**：它读 `~/.workbuddy/workbuddy.db` 里的会话列表，逐个比对日志是否找到。如果它报了某个会话名，说明那个会话的用量确实没算进来。此时按顺序排查：

1. 日志是不是被移到了 `~/.workbuddy/projects` 和项目 `archive/` 之外？→ 用 `WBTD_EXTRA_ROOTS` 指过去
2. 日志后缀是不是被改成了 `.bak` / `.json`？→ 改回 `.jsonl`
3. 是不是放在了 `archive/` 根目录下（少一层批次目录）？→ 套一层目录
4. 确实删掉了？→ 那部分数据无法恢复，属正常

命令行运行时同样会打印自检结果：

```bash
python src/build_dashboard.py

#   扫描根 ✓  C:\Users\you\.workbuddy\projects  (38 个文件)
#   扫描根 ✓  D:\...\archive  (1 个文件)
#   数据库校验 ✓  48 个会话 / 未删除 20 个，日志齐全
#   自检 ✓ 无遗漏、无重复
```

</details>

<details>
<summary>🧹 删除或归档会话，会影响统计吗</summary>

**WorkBuddy：归档不影响。** 归档只是在数据库里改个状态，日志文件原地不动，统计照旧。

**WorkBuddy：删除后文件通常还在，统计仍会算。** 它用的是软删除（`deleted_at` 标记），日志一般保留。这部分 token 是真花掉的，删掉会话不代表没消耗，所以面板仍然计入——从账单角度这是对的。

**DSH：归档同样不影响。** 归档只是在 `~/.dsh/storages/workspace.json` 的 `archivedSessionIds` 里记个标记，会话缓存原地不动，照常计入。

**DSH：彻底删除会话的话**，它的缓存文件可能被一并清掉，那部分统计就没了——这是删数据本身的结果，不是工具漏算。

**例外：** 如果 WorkBuddy 后续清理了已删除会话的日志文件，那部分数据也找不回来。自检不会把这种情况报成错误（已删除会话本就允许没有日志）。

</details>

## 💰 计费口径（重要）

这里有两层完全不同的东西，先分清，否则很容易把数字看错。

> **只用 DSH 的话，这一节大半可以跳过。** DSH 不涉及 WorkBuddy 积分，所有用量都归「直连」，按 `pricing.toml` 里的 DeepSeek 价格估算。下面关于积分的内容只对 WorkBuddy 有效。

**第一层：WorkBuddy 怎么扣你**

| 类型  | 标签   | 说明                                           |
| --- | ---- | -------------------------------------------- |
| 积分  | 🟦 蓝 | 走 WorkBuddy 套餐，扣 **WorkBuddy 积分**，不产生现金支出    |
| 直连  | 🟥 红 | 用你自己的 API Key 按 token 实付，**不扣 WorkBuddy 积分** |
| 免费  | ⬜ 灰  | 平台免费额度，两者都不计                                 |

**第二层：模型厂商怎么收钱**

| 方式   | 说明                        | 本工具怎么处理                  |
| ---- | ------------------------- | ------------------------ |
| 按量付费 | 按 token 计价，元/百万 token     | ✅ 记进 `pricing.toml`，可算金额 |
| 厂商订阅 | 包月（CodingPlan 等），不按 token | ❌ 折算不出单价，不统计             |
| 厂商积分 | 各家自己的积分 / 充值赠送体系          | ❌ 汇率各不相同，不换算             |

`pricing.toml` 里存的**只有第一列的 API 刊例价**（元/百万 token），跟任何厂商的积分体系都没关系。

> **本项目说的「积分」，只指 WorkBuddy 积分。** 智谱、Kimi、MiniMax 等也有自己的积分和套餐，1 积分值多少钱、能不能跨模型用，各是各的，和 WorkBuddy 无关。别把 `[plan] credit_price_cny = 0.05` 当成厂商积分的汇率——那是 WorkBuddy 套餐的抵扣价，只对 WorkBuddy 扣的积分有效。

判定方式是看该模型的日志里 `credit` 累加值：大于 0 归积分，等于 0 且名字含 `free` 归免费，否则归直连。

页面上**凡是标「元」的都只统计直连模型**，按 `pricing.toml` 的 API 刊例价估算。走按量付费时这就是实付；走厂商订阅或赠送额度时，这只是**等价价值**，不是账单。

**「模型性价比」列怎么读**：把「每百万 input 花多少」倒过来，数字越大越划算。两种计费方式用两种单位，因为币种不同，混着比没有意义：

| 计费 | 单位 | 含义 |
| --- | --- | --- |
| 积分 | M/千积分 | 1000 积分能跑多少百万 input |
| 直连 | M/元 | 1 元能跑多少百万 input |

它只看 input（缓存命中与否已经体现在单价里），不含 output——各模型的输出单价比例不同，混进去会让"性价比"变成另一个指标。要连 output 一起算，看「积分 / API」那一列的总额。

因为单位不同，这一列**用颜色区分**：蓝色是积分模型，红色是直连模型。数字统一一位小数，鼠标移到表头上能看到完整说明。

<details>
<summary>📐 积分性价比线怎么算</summary>

```
平衡点（元/千积分）= 积分部分折算金额 ÷ 该部分积分消耗 × 1000
```

腾讯云 Token Plan 文档确认：WorkBuddy 积分的抵扣价与各家 API 刊例价一致，所以这个比值相当稳定，可直接拿来比价：

- 低于这个价买积分 → 比直连划算
- 高于这个价 → 直接调 API 更省

</details>

## 🏷️ 价格表（pricing.toml）

**单价全部在 `pricing.toml` 里，代码里没有写死任何厂商价。** 加一个模型、改一次价格，都不用碰 Python。

开箱收录七家官方渠道（2026-12-04 核对官网价目页）：

| 厂商       | 收录模型                                                           |
| -------- | -------------------------------------------------------------- |
| DeepSeek | `deepseek-flash`、`deepseek-pro`（唯一分时计价：工作日高峰全价，其余半价）           |
| 智谱       | `glm-5.4`、`glm-5.3`、`glm-5.3-flash`、`glm-5.3-flashx`、`glm-5.2` |
| 月之暗面     | `kimi-k3.1-pro`、`kimi-k3`、`kimi-k2.7-code`                     |
| MiniMax  | `minimax-m4`、`minimax-m3.1-flash`、`minimax-m3`                 |
| 小米 MiMo  | `mimo-v2.6-pro`、`mimo-v2.6-flash`、`mimo-v2.6-pro-ultraspeed`   |
| 阶跃星辰     | `step-5`                                                       |
| 腾讯混元     | `hy4`、`hy4-flash`、`hy3`                                        |
| 免费额度     | 名字里带 `free` 的一律按 0 计                                           |

还有三个型号查不到官方价，留白处理（只统计 token）：`kimi-k3-2`、`kimi-k2.8-preview`、`space-bunny`。

小众厂商、第三方中转、自建服务都没收录——这类价格因人而异（中转加价、汇率、充值折扣），写死反而误导。**你自己补一条就行**，一分钟的事。

<details>
<summary>➕ 加一个模型的完整步骤</summary>

1. 打开 `pricing.toml`，复制文件末尾那段的模板；
2. `match` 填日志里出现的模型名，用 `*` 兜住前缀和后缀；
3. 单价按官网或你的账单填，`updated` 写核对当天；
4. 保存后重跑 `python src/build_dashboard.py`，立刻生效。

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

</details>

<details>
<summary>❓ 认不出来的模型会怎样</summary>

显示「未定价」：只统计 token，不计金额，页头右上角出现红色提示「⚠ N 次调用未定价」，鼠标移上去会列出是哪些模型、共多少 token，以及怎么补价格。

**宁可空着，也不猜。** 猜一个看着合理的数，比不给更糟——用户以为算清了，其实账是错的。

想知道该补哪几个，跑：

```bash
python src/update_prices.py
```

它会扫本地日志，把「有调用但没价」的模型按调用量列出来，顺带检查每条价格的核对日期（超过 90 天提醒复查）。

</details>

<details>
<summary>💰 积分、套餐和钱是什么关系</summary>

WorkBuddy 是**套餐订阅制**：买套餐拿到一批积分，调用时扣积分。积分本身不是钱，它的意义是「能抵多少 API 费用」。

**1 积分可抵扣 0.05 元的 API 用量**（20 积分抵 1 元）。这个抵扣价和各家 API 刊例价对得上——比如 Hy4 flash 扣 10 积分/百万输入，官网 API 价也是 0.5 元。

但**抵扣价不是你的购买成本**。没多少人按原价买积分，都是买套餐摊薄，实际每积分的成本通常明显低于 0.05 元。所以：

- 面板里的「API 等价成本」是**这批用量按 API 价值算多少钱**，不是**你花了多少钱**
- 「积分性价比线」把这个数换算成每千积分的抵扣价值，买套餐的单价低于它才划算
- 真正的账单是你买套餐付的那笔钱，面板算不出来，也不该去猜

`pricing.toml` 的 `[plan]` 段记的 `credit_price_cny = 0.05` 是**抵扣价**，不是购买价。

> **别和厂商积分混了。** 腾讯云 Token Plan 也有积分体系，基础定价看着和 WorkBuddy 像，但两者是独立体系，不能互相换算。智谱、Kimi、MiniMax 的积分更是各有一套。`credit_price_cny` 只对 WorkBuddy 扣的积分有效。

**CodingPlan**（腾讯云、智谱、Kimi 的编程订阅）是包月套餐，按月计费、不按 token，无法折算成单价，所以不在这张表里。

**订阅套餐有个坑**：Token Plan 明确写着"严禁 API 调用"，只能用在 AI 工具里。拿套餐 Key 写脚本批量跑，账号会被封。这一点跟"按量 API"是两回事。

</details>

### 价格会过期，怎么办

`update_prices.py` 列出每条价格距今多少天、单价多少、出处在哪，方便你隔一阵子核对一遍。

**这个脚本不联网**——各家价目页结构不一样，自动抓取容易悄悄抓错，不如人工看一眼。所以这个工具的网络行为是：**零**。日志在本机、价格在本机、HTML 也在本机。

不过你有 AI 助手，让它替你翻页最快：把 [`docs/update-prices-with-agent.md`](docs/update-prices-with-agent.md) 整段丢进 WorkBuddy 或 DSH，说一句「按这份文件更新 pricing.toml」。里面写清了每个条目对应的官方价目页、单位换算、匹配顺序的坑，以及「核实不了就不改」的规矩。它只改数字，改完给你一张新旧对照表，你点头才算数。

不放心就让助手只出报告不动文件——说一句「只核对，别改」就行。

## 🔒 安全与隐私

这个工具会读你的本地日志，所以你有权知道它到底碰了什么。

**读**：`~/.workbuddy/projects/**/*.jsonl`、`~/.workbuddy/workbuddy.db`、`~/.dsh/storages/**`。就这些。

**写**：`token_dashboard.html`（面板本身）、`wb_snapshot.json`（历史快照兼解析缓存，见折叠里的说明）、`_last_run.log`（上次运行的时间戳）。点「创建桌面快捷方式」时再多一个 `.lnk`。

这些东西都写在固定数据目录里（Windows `%USERPROFILE%\WhoAteMyRice`，macOS `~/Library/Application Support/WhoAteMyRice`，Linux `~/.local/share/who-ate-my-rice`），跟程序装在哪无关。所以同一台机器上装了技能、又另外解压了发行包时，两边共用同一份快照；换目录、升级、装第二个版本都不会丢历史。老版本放在安装目录里的快照，第一次跑到新位置会自动搬过去。

**不碰**：环境变量里的 API Key、浏览器数据、SSH 密钥、系统凭据管理器、注册表。

**不联网**。包里每个 `.py` 都没有任何联网调用，可以自己验证：

```bash
grep -rnE "\b(requests|urllib|http\.client|socket|ssl|ftplib|smtplib)\b" *.py
```

没有输出就是没有。全部依赖只有 Python 标准库（`json`、`sqlite3`、`pathlib` 这些），没有 pip 包，也就不存在依赖投毒这条路径。代码里唯一看起来"危险"的导入是 `subprocess`，用途只有两个：探测哪个 Python 能跑、启动 `build_dashboard.py`。

杀毒软件 0 检测不等于没有后门——它只匹配已知特征，查不出逻辑后门。真正的保证来自源码：包里的 `.py` 就是仓库里这些文件，没有编译产物，可以逐行对照。**欢迎审计，发现问题请开 issue。**

## ❓ 常见问题

**生成的表格是空的？**
先看页面底部的「数据自检」，它会告诉你是扫描根不对、还是文件位置不对。

- WorkBuddy：常见原因是 `~/.workbuddy/projects` 下没有 `.jsonl`，或日志里缺 `usage` 字段（版本差异导致字段名变化，可对照 `parse_usage()` 调整）
- DSH：看 `~/.dsh/storages/session_projcache/sessions` 是否存在、里面有没有 `session-*.json`（在 DSH 里正常聊过天就会有）

**只用 DSH，没有官方数字可比？**
DSH 界面不显示 token 明细，没有能对照的数。判断统计是否完整，看自检里扫描根有没有命中 `~/.dsh/storages/session_projcache/sessions`、文件数跟实际会话数对不对得上。

**数字比 WorkBuddy 官方显示的少？**
先看「数据自检」里的数据库校验。如果报了具体会话名，按 [数字对不上怎么办](#数字对不上怎么办) 逐步排查。如果自检全绿，那说明差异来自口径：官方界面可能按套餐结算，本工具是按日志里逐条 `credit` 累加。

**积分列显示 `—`？**
该模型是直连或免费计费，本来就不扣积分。

**性价比线每个时间区间数值不一样？**
正常。不同区间的模型构成、命中率不同，折算出的均价会小幅波动（一般在 ±5% 内）。

**支持 Cursor / Claude Code / 其他工具吗？**
不支持，目前只解析 WorkBuddy 与 DSH 的日志格式——别家的记录结构不一样，得各写一套解析。想加的话，最有用的第一步是开个 issue 贴一段匿名后的日志样本（把内容换掉、只留结构）。

**安装包和技能，装哪个？**
同一份代码，两种用法：安装包是「你自己看图表」，技能是「让 AI 助手看完讲给你听」。都装也不冲突，读的是同样的日志，而且共用同一个固定数据目录——快照只有一份，不会各存各的。

**数据会外泄吗？**
不会。脚本只读本地日志，产物是一个本地 HTML，没有任何网络请求。

<details>
<summary>📁 目录结构</summary>

GitHub 仓库是完整项目；SkillHub 上架的只是其中一块（只读文件、不调系统命令的那部分）。
代码只有一份，住在 `src/`；技能包由构建从 `src/` 挑脚本装配，不存第二份。

```
src/                         全部运行时代码 + 它读的价格表
  build_dashboard.py         主脚本：扫描日志 → 聚合 → 生成 HTML
  api_cost.py                命令行版：只在终端打印花费明细
  update_prices.py           价格体检：提示哪条该复查了（不联网）
  launcher.py                刷新 + 打开浏览器（负责找 Python，只进人用包）
  pricing.toml               价格表：单价、汇率、模型匹配规则（可自行增删）
skill/                       技能源：只放能上架的东西
  SKILL.md                   助手怎么用这份技能
  install.py                 把技能装进本机的各个 agent（复制式）
  references/                给助手看的细则（结论口径、价目核对指南）
packaging/                   发行包里要用的入口脚本与说明，构建时按平台拷进包
  win/bundled/  win/slim/    Windows 两个变体的 .bat 模板（含 3-装进AI助手）
  unix/                     Linux / macOS 包的使用说明
  README.txt                各平台共用的短说明
assets/                      icon.ico（窗口/快捷方式图标）、icon-512.png（市场列表图）
tools/                       内部工具，不随包
  build_win_package.py       Windows 轻量版 / 完整版打包
  build_skill_package.py     技能包装配（INCLUDE 清单 + --install 复制安装）
  build.spec                 PyInstaller 配置（Linux / macOS 单文件）
  pyinstaller_entry.py       打包产物入口
  launch.bat                 源码模式下的 Windows 双击入口
  check_style.py / check_md.py / skillhub_status.py / gh.py / vt_scan.py
docs/                        README 截图、发布说明存档、维护手册、让助手核对价格表的说明
  releases/                  每个版本的发布说明
.github/workflows/           三平台自动构建与发布
../archive/                  历史会话日志归档（不在仓库内，见「数据从哪来」）
```

发版时把技能装到本机（复制，不用联结）：

```
python tools/build_skill_package.py --version 1.3.3 --out dist --install
```

装的是刚装配出来的发布版，开发中没发布的改动不会悄悄生效。想试未发布的改动，
直接跑 `python src/build_dashboard.py`。

</details>

## 📄 License

GPL-3.0-or-later，全文见 [`LICENSE.md`](LICENSE.md)。
