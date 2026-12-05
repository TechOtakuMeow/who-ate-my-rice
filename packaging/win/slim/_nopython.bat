@echo off
echo.
echo   [没有找到可用的 Python]
echo.
echo   这个轻量版需要 Python 3.11 或更高版本才能运行。
if exist "%USERPROFILE%\.workbuddy" (
    echo.
    echo   检测到 WorkBuddy：它自带 Python，但这次没找到能用的。
    echo   升级后旧版本目录可能已被清掉，重开一次 WorkBuddy 客户端再试。
)
if exist "%USERPROFILE%\.dsh" (
    echo.
    echo   检测到 DeepSeekHarness：它自带 Python 3.12，但运行时还没生成。
    echo   在 DSH 里让它读写一次 docx / xlsx，之后再双击本文件。
)
echo.
echo   其他办法：
echo     1. 到 https://www.python.org/downloads/ 下载 3.11 或更高版本
echo        安装时务必勾选 "Add python.exe to PATH"
echo     2. 改用完整版（full 那个 zip），里面已经带了 Python
echo.
pause
exit /b 0
