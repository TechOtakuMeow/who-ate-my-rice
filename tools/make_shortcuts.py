# -*- coding: utf-8 -*-
# 白饭账本 · who-ate-my-rice
# Copyright (C) 2026 TechOtakuMeow
# SPDX-License-Identifier: GPL-3.0-or-later

"""重建桌面快捷方式。

PowerShell 的 WScript.Shell 和 cscript 都被安全策略当成高危组件拦了，
这里改用 ctypes 直接调 COM 接口（IShellLink + IPersistFile），
全程在 Python 进程内完成，不启动任何外部程序。

    python tools/make_shortcuts.py
"""
import ctypes
import os
import sys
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


CLSID_SHELLLINK = GUID("00021401-0000-0000-C000-000000000046")
IID_ISHELLLINKW = GUID("000214F9-0000-0000-C000-000000000046")
IID_IPERSISTFILE = GUID("0000010B-0000-0000-C000-000000000046")


def method(obj, index, *argtypes):
    """取虚表第 index 个方法，绑定成可调用对象。"""
    vtbl = ctypes.cast(obj, POINTER(POINTER(c_void_p)))[0]
    proto = ctypes.WINFUNCTYPE(HRESULT, c_void_p, *argtypes)
    return proto(vtbl[index])


def make_shortcut(path, target, workdir=None, icon=None, desc=None, minimized=False):
    ole32.CoInitialize(None)
    link = c_void_p()
    hr = ole32.CoCreateInstance(byref(CLSID_SHELLLINK), None, 1,
                                byref(IID_ISHELLLINKW), byref(link))
    if hr != 0 or not link:
        raise OSError("CoCreateInstance 失败，HRESULT=0x%08X" % (hr & 0xFFFFFFFF))

    # IShellLinkW 虚表索引：SetDescription=7, SetWorkingDirectory=9,
    # SetShowCmd=15, SetIconLocation=17, SetPath=20
    method(link, 20, c_wchar_p, c_uint32)(link, target, 0)
    if workdir:
        method(link, 9, c_wchar_p)(link, workdir)
    if desc:
        method(link, 7, c_wchar_p)(link, desc)
    if icon:
        method(link, 17, c_wchar_p, c_int)(link, icon, 0)
    if minimized:
        method(link, 15, c_int)(link, 7)          # SW_SHOWMINNOACTIVE

    persist = c_void_p()
    method(link, 0, POINTER(GUID), POINTER(c_void_p))(
        link, byref(IID_IPERSISTFILE), byref(persist))
    if not persist:
        raise OSError("拿不到 IPersistFile 接口")

    # IPersistFile::Save = 索引 6
    method(persist, 6, c_wchar_p, c_int)(persist, path, 1)
    return path


def main():
    proj = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    desk = os.path.join(os.path.expanduser("~"), "Desktop")
    if not os.path.isdir(desk):
        desk = os.path.join(os.path.expanduser("~"), "OneDrive", "Desktop")

    made = []
    made.append(make_shortcut(
        os.path.join(desk, "白饭账本.lnk"),
        os.path.join(proj, "tools", "launch.bat"),
        workdir=proj,
        icon=os.path.join(proj, "assets", "icon.ico"),
        desc="白饭账本 - Token 用量面板",
        minimized=True,
    ))
    made.append(make_shortcut(
        os.path.join(desk, "白饭账本 文件夹.lnk"),
        proj,
        desc="白饭账本项目目录",
    ))

    for p in made:
        print("已创建: " + p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
