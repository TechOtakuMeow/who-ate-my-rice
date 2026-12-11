# -*- coding: utf-8 -*-
# 白饭账本 · who-ate-my-rice
# Copyright (C) 2026 TechOtakuMeow
# SPDX-License-Identifier: GPL-3.0-or-later

"""刷新面板数据并打开浏览器。由「启动.bat」以无窗口方式调用。

找 Python 的顺序（每一级都实跑验证，不只看文件在不在）：

    1. 包内自带的 python\\            —— 完整版
    2. WorkBuddy 自带的              —— 升级后旧版本目录可能被删，逐个验证
    3. DeepSeekHarness 的运行时       —— ~/.dsh 下那份，首次用 Office 功能后才生成
    4. DSH 安装目录里的原始 payload    —— 运行时还没复制出来时兜底，靠注册表定位
    5. PATH 里的 python              —— 可能是应用商店占位程序，验证能挡掉
    6. 当前进程的解释器

一个都不可用时打印分情况诊断，而不是甩一句"找不到 Python"。
本文件必须能在老解释器上跑起来（它可能就是被拉来救场的那个），所以不用新语法。
"""
import os
import subprocess
import sys
import webbrowser
from pathlib import Path

BASE = Path(__file__).resolve().parent
SCRIPT = BASE / "build_dashboard.py"

APP_DIR = "WhoAteMyRice"


def _data_dir():
    """面板与运行日志的固定位置，跟装在哪无关。

    必须跟 build_dashboard._data_dir() 算出同一个目录：技能和发行包装在一起时，
    谁来跑都读写同一份快照。环境变量 WBTD_DATA_DIR 可以整体改到别处。
    """
    override = (os.environ.get("WBTD_DATA_DIR") or "").strip()
    if override:
        return Path(override).expanduser().resolve()
    home = Path.home()
    if os.name == "nt":
        return home / APP_DIR
    if sys.platform == "darwin":
        return home / "Library" / "Application Support" / APP_DIR
    xdg = (os.environ.get("XDG_DATA_HOME") or "").strip()
    return (Path(xdg) if xdg else home / ".local" / "share") / "who-ate-my-rice"


DATA = _data_dir()
# WBTD_OUT 优先，跟 build_dashboard 保持一致：设了就跟着它找产物
_OUT = (os.environ.get("WBTD_OUT") or "").strip()
HTML = (Path(_OUT).expanduser() if _OUT else DATA) / "token_dashboard.html"
LOG = DATA / "_last_run.log"

WIN = os.name == "nt"
PY_EXE = "python.exe" if WIN else os.path.join("bin", "python3")

# 子进程一律不建控制台窗口。
# 这里用的是 python.exe（控制台版）而不是 pythonw.exe，不抑制的话每跑一次
# 都会弹出一个黑窗，一直挂到 build_dashboard.py 结束（本机 5–9 秒）。
_NO_WINDOW = 0
if WIN:
    _NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _usable(exe):
    """能跑、且带 tomllib（3.11+）才算数。

    Windows 应用商店那个占位 python.exe 能被 where 找到却跑不起来；
    WorkBuddy 升级后旧版本目录里的解释器也可能已被删。所以一律实跑一次。
    """
    try:
        r = subprocess.run([str(exe), "-c", "import tomllib"],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           timeout=20, creationflags=_NO_WINDOW)
        return r.returncode == 0
    except Exception:
        return False


def _version_key(name):
    """把 "3.13.12" 这类目录名转成可排序的元组，认不出来的排最后。"""
    parts = []
    for piece in str(name).replace("-", ".").split("."):
        if piece.isdigit():
            parts.append(int(piece))
        else:
            return (-1,)
    return tuple(parts) or (-1,)


def _workbuddy_candidates():
    """WorkBuddy 自带的解释器。

    versions 目录下是具体版本号（如 3.13.12），另有一个叫 current 的**文件**，
    内容就是当前版本号。先按 current 指的那份找，再按版本号从新到旧兜底——
    升级后 current 会先指向新版本，而旧目录可能已经被删。
    """
    root = Path.home() / ".workbuddy" / "binaries" / "python" / "versions"
    if not root.is_dir():
        return []

    out = []
    used = set()
    pointer = root / "current"
    if pointer.is_file():
        try:
            name = pointer.read_text(encoding="utf-8", errors="ignore").strip()
        except OSError:
            name = ""
        if name:
            p = root / name / "python.exe"
            if p.is_file():
                out.append(p)
                used.add(name)

    try:
        dirs = [d for d in root.iterdir() if d.is_dir() and d.name not in used]
    except OSError:
        dirs = []
    for d in sorted(dirs, key=lambda p: _version_key(p.name), reverse=True):
        p = d / "python.exe"
        if p.is_file():
            out.append(p)
    return out


def _dsh_homes():
    """DSH 主目录：显式 DSH_HOME 优先（空值视为未设置），否则 ~/.dsh。"""
    homes = []
    env = (os.environ.get("DSH_HOME") or "").strip()
    if env:
        homes.append(Path(env))
    default = Path.home() / ".dsh"
    if default not in homes:
        homes.append(default)
    return homes


def _dsh_install_dirs():
    """从注册表卸载项找 DSH 安装目录，用于定位安装包里的原始 payload。

    DSH 的 Python 运行时是首次调用「读写 Office 文件」这类工具时，才从安装目录
    复制到 ~/.dsh 下的。新装用户还没触发过时，只能回到安装目录里直接用那份。
    读不到注册表就返回空列表——不影响主流程。
    """
    if not WIN:
        return []
    try:
        import winreg
    except Exception:
        return []

    subs = [
        (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
    ]
    found = []
    for hive, sub in subs:
        try:
            with winreg.OpenKey(hive, sub) as key:
                total = winreg.QueryInfoKey(key)[0]
                for i in range(total):
                    try:
                        name = winreg.EnumKey(key, i)
                        with winreg.OpenKey(key, name) as sk:
                            try:
                                display = str(winreg.QueryValueEx(sk, "DisplayName")[0])
                            except OSError:
                                continue
                            if "deepseek" not in display.lower():
                                continue
                            try:
                                loc = str(winreg.QueryValueEx(sk, "InstallLocation")[0]).strip()
                            except OSError:
                                continue
                            if loc and Path(loc).is_dir():
                                found.append(Path(loc))
                    except OSError:
                        continue
        except OSError:
            continue
    return found


def _dsh_candidates():
    """DSH 的两个来源：已复制出来的运行时，以及安装目录里的原始 payload。"""
    out = []

    # DSH 主进程会设这个变量，直接指向安装包里的 payload
    primary = (os.environ.get("DSH_PRIMARY_RUNTIME") or "").strip()
    if primary:
        out.append(Path(primary) / "dependencies" / "python" / PY_EXE)

    for home in _dsh_homes():
        out.append(home / "dsh-runtimes" / "dsh-primary-runtime" / "dependencies" / "python" / PY_EXE)

    for install in _dsh_install_dirs():
        out.append(install / "resources" / "runtime" / "primary-runtime" / "dependencies" / "python" / PY_EXE)
    return out


def _path_candidates():
    return [Path("python.exe"), Path("python")] if WIN else [Path("python3"), Path("python")]


def find_python():
    """返回第一个可用的解释器路径；一个都没有返回 None。"""
    cands = [BASE / "python" / "python.exe"]
    cands += _workbuddy_candidates()
    cands += _dsh_candidates()
    cands += _path_candidates()
    if sys.executable:
        cands.append(Path(sys.executable))

    seen = set()
    for c in cands:
        key = str(c).lower()
        if key in seen:
            continue
        seen.add(key)
        if c.is_absolute() and not c.is_file():
            continue
        if _usable(c):
            return str(c)
    return None


def diagnose():
    """找不到解释器时，说清楚是哪种情况，别让人去猜。"""
    lines = []
    home = Path.home()
    wb = home / ".workbuddy"
    dsh = home / ".dsh"

    if wb.is_dir():
        root = wb / "binaries" / "python" / "versions"
        if root.is_dir():
            lines.append("  · WorkBuddy 装了，但自带的 Python 跑不起来或版本低于 3.11。")
            lines.append("    升级后旧版本目录可能已被清掉：重开一次 WorkBuddy 客户端再试。")
        else:
            lines.append("  · WorkBuddy 装了，但没找到它自带的 Python：重开一次客户端再试。")

    if dsh.is_dir():
        rt = dsh / "dsh-runtimes" / "dsh-primary-runtime" / "dependencies" / "python"
        if rt.is_dir():
            lines.append("  · 找到 DeepSeekHarness 的运行时了，但跑不起来（可能复制中断，或版本低于 3.11）。")
        else:
            lines.append("  · 检测到 DeepSeekHarness，但它的 Python 运行时还没生成。")
            lines.append("    在 DSH 里让它读写一次 docx / xlsx，运行时才会复制出来，之后再双击「启动.bat」。")
        if not _dsh_install_dirs():
            lines.append("    （没能在注册表里找到 DSH 安装目录，无法直接借用安装包里的那份。）")

    if not lines:
        lines.append("  · 这台机器上没有 WorkBuddy，也没检测到 DeepSeekHarness。")

    return lines


def _say(text=""):
    """打印，遇到编码不下的字符就替换掉，不让提示本身崩掉。"""
    try:
        print(text)
    except UnicodeEncodeError:
        enc = getattr(sys.stdout, "encoding", None) or "utf-8"
        print(str(text).encode(enc, "replace").decode(enc, "replace"))


def log(msg):
    try:
        DATA.mkdir(parents=True, exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            from datetime import datetime
            f.write("%s | %s\n" % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), msg))
    except Exception:
        pass


def _desktop_dir():
    """桌面目录。WBTD_SHORTCUT_DIR 可覆盖，方便测试。"""
    env = (os.environ.get("WBTD_SHORTCUT_DIR") or "").strip()
    if env:
        p = Path(env)
        p.mkdir(parents=True, exist_ok=True)
        return p
    home = Path.home()
    for cand in (home / "Desktop", home / "OneDrive" / "Desktop"):
        if cand.is_dir():
            return cand
    return home


def _entry_bat():
    """启动入口。发布包里是「1-双击启动.bat」，源码目录里是 launch.bat。"""
    for name in ("1-双击启动.bat", "启动.bat", "launch.bat"):
        p = BASE / name
        if p.is_file():
            return p
    return None


def _make_lnk(path, target, workdir, icon, desc):
    """用 ctypes 直接调 COM 建 .lnk。

    不用 PowerShell 的 WScript.Shell、也不用 cscript：这两样在不少机器上
    被安全策略当成高危组件拦掉，报错还很难看懂。
    """
    import ctypes
    from ctypes import POINTER, byref, c_int, c_uint32, c_void_p, c_wchar_p

    ole32 = ctypes.WinDLL("ole32")
    HRESULT = ctypes.c_long

    class GUID(ctypes.Structure):
        _fields_ = [("Data1", c_uint32), ("Data2", ctypes.c_uint16),
                    ("Data3", ctypes.c_uint16), ("Data4", ctypes.c_ubyte * 8)]

        def __init__(self, s):
            super().__init__()
            a, b, c, d, e = s.split("-")
            self.Data1 = int(a, 16)
            self.Data2 = int(b, 16)
            self.Data3 = int(c, 16)
            rest = d + e
            for i in range(8):
                self.Data4[i] = int(rest[i * 2:i * 2 + 2], 16)

    clsid = GUID("00021401-0000-0000-C000-000000000046")   # ShellLink
    iid_link = GUID("000214F9-0000-0000-C000-000000000046")  # IShellLinkW
    iid_persist = GUID("0000010B-0000-0000-C000-000000000046")  # IPersistFile

    def method(obj, index, *argtypes):
        vtbl = ctypes.cast(obj, POINTER(POINTER(c_void_p)))[0]
        proto = ctypes.WINFUNCTYPE(HRESULT, c_void_p, *argtypes)
        return proto(vtbl[index])

    ole32.CoInitialize(None)
    link = c_void_p()
    hr = ole32.CoCreateInstance(byref(clsid), None, 1, byref(iid_link), byref(link))
    if hr != 0 or not link:
        raise OSError("CoCreateInstance 失败，HRESULT=0x%08X" % (hr & 0xFFFFFFFF))

    # IShellLinkW 虚表：SetDescription=7, SetWorkingDirectory=9, SetShowCmd=15,
    # SetIconLocation=17, SetPath=20
    method(link, 20, c_wchar_p, c_uint32)(link, str(target), 0)
    method(link, 9, c_wchar_p)(link, str(workdir))
    method(link, 7, c_wchar_p)(link, desc)
    if icon and Path(icon).is_file():
        method(link, 17, c_wchar_p, c_int)(link, str(icon), 0)
    method(link, 15, c_int)(link, 7)                 # SW_SHOWMINNOACTIVE

    persist = c_void_p()
    method(link, 0, POINTER(GUID), POINTER(c_void_p))(
        link, byref(iid_persist), byref(persist))
    if not persist:
        raise OSError("拿不到 IPersistFile 接口")
    method(persist, 6, c_wchar_p, c_int)(persist, str(path), 1)   # Save
    return path


def create_shortcut():
    """在桌面放一个「白饭账本」快捷方式，指向本目录的启动 bat。"""
    if not WIN:
        _say("这个功能只支持 Windows。")
        return 1

    entry = _entry_bat()
    if not entry:
        _say("没找到启动用的 .bat，快捷方式没做成。")
        _say("请确认解压时保留了全部文件。")
        return 1

    desk = _desktop_dir()
    lnk = desk / "白饭账本.lnk"
    try:
        _make_lnk(lnk, entry, BASE, BASE / "icon.ico", "白饭账本 · Token 用量面板")
    except Exception as e:
        _say("创建快捷方式失败：%r" % (e,))
        _say("可以手动操作：右键「%s」→ 发送到 → 桌面快捷方式。" % entry.name)
        return 1

    _say()
    _say("  已创建：%s" % lnk)
    _say()
    _say("  以后直接双击桌面上那个「白饭账本」就行，")
    _say("  不用再进这个文件夹，也不用管哪个是 .py。")
    _say()
    _say("  注意：如果以后把这个文件夹挪了位置，桌面图标会失效，")
    _say("  回到新位置重新双击一次本文件即可。")
    _say()
    return 0


def main():
    if "--shortcut" in sys.argv[1:]:
        return create_shortcut()

    log("start, base=%s" % BASE)

    if not SCRIPT.exists():
        log("abort: build_dashboard.py missing")
        _say("找不到 build_dashboard.py，请把整个文件夹解压后再运行。")
        return 1

    py = find_python()
    if not py:
        log("abort: no usable python")
        _say()
        _say("  没有找到可用的 Python（需要 3.11 或更高版本）。")
        _say()
        for line in diagnose():
            _say(line)
        _say()
        _say("  三种办法，任选一种：")
        _say("    1. 装了 WorkBuddy：重开一次客户端再试（它自带 Python）")
        _say("    2. 装了 DeepSeekHarness：在它里面读写一次 docx / xlsx，再回来双击")
        _say("    3. 换用完整版（full 那个 zip），里面已经带了 Python")
        _say()
        _say("  也可以自己装 Python：https://www.python.org/downloads/")
        _say("  安装时勾选 \"Add python.exe to PATH\"。")
        _say()
        return 1

    log("python=%s" % py)

    try:
        r = subprocess.run([py, str(SCRIPT)], cwd=str(BASE),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           timeout=180, creationflags=_NO_WINDOW)
        log("exit=%d stdout=%s stderr=%s" % (
            r.returncode,
            r.stdout.decode("utf-8", "ignore").strip(),
            r.stderr.decode("utf-8", "ignore").strip()))
    except Exception as e:
        log("run error: %r" % (e,))

    if not HTML.exists():
        log("abort: html missing")
        return 1

    log("html mtime=%s" % HTML.stat().st_mtime)
    try:
        webbrowser.open(HTML.as_uri())
        log("opened %s" % HTML.as_uri())
    except Exception as e:
        log("open error: %r" % (e,))

    return 0


if __name__ == "__main__":
    sys.exit(main())
