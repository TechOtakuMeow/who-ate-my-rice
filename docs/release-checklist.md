# 发布清单

一条规矩先记住：**先上 SkillHub 过安全审核，过了才发 GitHub。** 审核不过就停下，按报告改，别急着让 CI 出包。

GitHub 的 tag 一推就会触发自动构建并直接创建 Release，没有「先构建不发布」的中间态。所以闸门必须放在打 tag **之前**。

## 顺序

| # | 做什么 | 命令 / 判据 |
|---|---|---|
| 1 | 改完、自查完，提交推送 | `git push origin main` |
| 2 | 版本号定下来，写发布说明 | 版本号四处一起改：`skill/SKILL.md` 的 frontmatter `version` 与正文「版本 **X.Y.Z**」、README 的装配示例、`tools/build_skill_package.py` 的示例。CI 的 preflight 只校验第一处，其余靠自查。发布说明写 `docs/releases/<tag>.md`，跑 `tools/check_md.py`（语法）和 `tools/check_style.py`（风格）；小节固定 `📥 下载` / `▶️ 运行方式` / `🆕 本次更新` / `⚠️ 已知限制`，规则见技能 `github-markdown` 的 `references/house-style.md` |
| 3 | 打技能包 | `python tools/build_skill_package.py --version X.Y.Z --install` |
| 4 | **传 SkillHub** | `python ~/.skillhub/skills_store_cli.py publish ~/.workbuddy/skills/who-ate-my-rice --version X.Y.Z --changelog "…"` |
| 5 | **等审核** | `python tools/skillhub_status.py --expect X.Y.Z --wait`（每分钟查一次，一般 3–10 分钟出结果） |
| 6 | 过了才打 tag | `git tag -a vX.Y.Z -m "…"` + `git push origin vX.Y.Z`。tag 必须与 `skill/SKILL.md` 的 `version` 一致，CI 的 preflight 会拦 |
| 7 | 等 CI，核对资产 | 5 个平台包 + 1 个技能包；`tools/gh.py` 查 |
| 8 | 核对 Release 正文 | 正文由 CI 从 `docs/releases/<tag>.md` 带出，`vt_scan.py` 自动补安全检测表；确认表里每个文件都是 0 报毒 |

第 5 步退出码 0、且结论是「可以发 GitHub」才往下走。**非 0 就停。**

审核没那么慢，别按半小时估——实测 3–10 分钟。`--wait` 默认 60 秒一查、最多等 15 分钟。

## CI 失败怎么办

**任一平台失败，publish 会跳过，不会建 Release。** 这是 1.3.1 之后改的：以前 publish 带 `always()`，unix 三平台全挂也照样发了个只有 3 个资产的半成品。

处理顺序：

1. `tools/gh.py ci logs <run-id> --job <label>` 看原始报错，修
2. commit 推 main
3. **删 tag，在修复提交上重打**——本项目唯一允许删 tag 的场景，先例 v1.2.2、v1.3.1

```bash
git tag -d vX.Y.Z
git push origin :refs/tags/vX.Y.Z
git tag -a vX.Y.Z -m "…"
git push origin vX.Y.Z
```

SkillHub 那版不用重传：版本号没变、内容没变，审核记录还在。

## 审核没过怎么办

```bash
python tools/skillhub_status.py --expect X.Y.Z     # 看是哪个引擎报的、statusText 是什么
```

脚本会打出每个引擎的 `status` 和报告链接。打开链接看具体条目，改完再提。

**版本号照旧用。** 审核不通过时平台会把整次提交打回、不占版本号，所以改完用**同一个版本号**重新提交即可——否则每被拒一次版本号就跳一格，最后发布号跟实际改动对不上。

会看到 409「版本已存在」的情况只有一种：**这个版本已经过审上架了**。那时还想改内容，才需要换新号（1.2.1）。

## CI 也有一道闸

`.github/workflows/build-release.yml` 的 publish job 第一步就是 `tools/skillhub_status.py --expect ${GITHUB_REF_NAME#v}`。也就是说**就算忘了第 5 步**，手里没有过审版本时推 tag，CI 会在发布前中止，包不会出来。

它查的是公开版本列表（不需要令牌）：能公开列出＝已过审。SkillHub 自身故障导致查不到时，这一步会误拦——临时注释掉可以，但别当成常规做法。

## SkillHub 审核状态怎么读

```bash
python tools/skillhub_status.py                # 本项目
python tools/skillhub_status.py --slug 别的   # 别的技能
```

带令牌时（`~/.skillhub/credentials.json`，`skillhub login` 写的）会显示每个安全引擎的结果：

```
技能：who-ate-my-rice  最新版本：1.2.0
  ✓ keen   benign 安全，无风险
  ✓ sanbu  benign 安全，无风险
结论：可以发 GitHub
```

`status` 不是 `benign` 的都算没过。没有 `securityReports` 字段，通常意味着还没扫完或版本没进审核队列，再等一会儿。

## 已知的坑

- **`LICENSE` 会被 400 拒**：市场按扩展名白名单收文件，无后缀的许可文件收不了，装配时改名 `LICENSE.txt`
- **`version` 必须是 SemVer**：`1.2.0` 可以，`v1.2.0` 会被校验拒
- **别把 sanbu 的报告链接写进仓库**：它是带签名的临时地址，含云厂商 Secret ID，GitHub push protection 会直接拒推（GH013）。`vt_scan.py` 已自动跳过这类链接，只留 SkillHub 页面；真要贴报告就把链接放 Release 正文（走 API 推送），别进 git
- **发布页不许出现「刚提交」「分析中」这类占位文案**：`vt_scan.py` 现在会轮询到出结果为止（默认最多 15 分钟），没等到就不写那一行并在日志里点名。这类话一旦写上去就永远留在页面上
- **刚 publish 完公开页可能还是空的**：带令牌的接口已经能看到版本，公开列表要等一小会儿。别急着判定失败，隔几分钟再查
- **被打回和已上架是两回事**：打回不占版本号，同一号可重提；已上架才会 409。别一看到「版本已存在」就以为被拒过
- **发布频率有上限**：短时间内反复提交会命中 429，按提示等
