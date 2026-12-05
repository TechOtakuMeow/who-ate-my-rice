@echo off
setlocal
cd /d "%~dp0"
title 白饭账本 - 创建桌面快捷方式

call "_findpy.bat"
if not defined PY call "_nopython.bat"
if not defined PY exit /b 1

"%PY%" "launcher.py" --shortcut
echo.
pause
endlocal
