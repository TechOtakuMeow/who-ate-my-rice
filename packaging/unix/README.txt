白饭账本 · Linux / macOS 版
================================

这是一个单文件程序，不需要另外安装 Python。

用法
----
解压后运行：

    ./who-ate-my-rice

面板和快照写在固定目录，不落在程序旁边：

    Linux    ~/.local/share/who-ate-my-rice/
    macOS    ~/Library/Application Support/WhoAteMyRice/

运行完会尝试自动打开那个目录里的 token_dashboard.html。
这样换目录、升级、或者同时装了技能，历史统计都接得上。

想换输出位置：

    WBTD_OUT=/某个目录 ./who-ate-my-rice

想整体挪数据目录：

    WBTD_DATA_DIR=/某个目录 ./who-ate-my-rice


macOS 用户必读
--------------
这个程序没有做代码签名（签名需要每年 99 美元的 Apple 开发者账号）。
从浏览器下载后第一次运行，系统会拦下来，提示
「无法打开，因为无法验证开发者」。

三种绕过方式，任选一种：

  1. 在访达里右键点击程序 → 选「打开」→ 弹窗里再点一次「打开」

  2. 终端里跑一次（把路径换成实际位置）：

         xattr -d com.apple.quarantine ./who-ate-my-rice

     之后就能正常双击或运行

  3. 系统设置 → 隐私与安全性 → 页面底部找到被拦的提示 → 点「仍要打开」

只需要做一次，之后系统不再拦。


Linux 用户
----------
解压后如果提示没有执行权限：

    chmod +x ./who-ate-my-rice


想让 AI 助手替你读结论
----------------------
包里带了一份技能（skill 目录）。装进本机的 AI 助手之后，不用开面板，
直接问「这个月用了多少 token」「缓存命中率多少」「买积分还是充 API」：

    python3 skill/install.py

它会探测 ~/.workbuddy/skills、~/.qclaw/skills、~/.claude/skills 等位置，
逐个问你要不要装。认不出的 agent 用 --dest 指定它的技能根目录。

只用 DeepSeekHarness 命令行这类没有技能机制的环境？跳过这一步，直接跑
程序看图表，数据完全一样。


数据从哪来
----------
自动读取本机这两处：

  WorkBuddy        ~/.workbuddy/projects
  DeepSeekHarness  ~/.dsh/storages/session_projcache/sessions

装了哪个就读哪个，两个都装就一起统计，一个都没有会提示实际查找的路径。

只读，不修改日志、不联网、不上传任何内容。


路径不对怎么办
--------------
用环境变量指定：

    WBTD_ROOT=/path/to/workbuddy/projects ./who-ate-my-rice
    WBTD_DSH_ROOT=/path/to/dsh/sessions ./who-ate-my-rice

如果某个工具确实装了但没被识别，多半是它把数据放在了别的位置。
欢迎反馈实际路径，后续版本会加进自动探测列表。
