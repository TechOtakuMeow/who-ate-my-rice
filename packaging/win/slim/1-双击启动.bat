@echo off
setlocal
cd /d "%~dp0"
title 白饭账本

call "_findpy.bat"
if not defined PY call "_nopython.bat"
if not defined PY exit /b 1

echo 正在生成面板，请稍候...
"%PY%" "launcher.py"
if errorlevel 1 (
    echo.
    echo   运行出错了，请把上面的信息截图反馈。
    pause
    exit /b 1
)
echo.
echo   面板已打开。想以后直接从桌面点开，双击「2-创建桌面快捷方式.bat」。
echo   这个窗口可以关掉了。
ping -n 6 127.0.0.1 >nul
endlocal
