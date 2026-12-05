@echo off
setlocal
cd /d "%~dp0"
title 白饭账本 - 创建桌面快捷方式

"%~dp0python\python.exe" "%~dp0launcher.py" --shortcut
echo.
pause
endlocal
