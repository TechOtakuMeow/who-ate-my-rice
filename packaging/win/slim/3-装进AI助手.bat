@echo off
setlocal
cd /d "%~dp0"
title 白饭账本 · 装进 AI 助手

if not exist "skill\install.py" (
    echo 这个包里没有 skill 目录，装不了。
    pause
    exit /b 1
)

rem 找 Python：轻量版用 _findpy.bat（和启动脚本同一套探测逻辑），
rem 完整版用自带的 python\python.exe，都没有再试 PATH。
set "PY="
if exist "_findpy.bat" call "_findpy.bat"
if not defined PY if exist "python\python.exe" set "PY=python\python.exe"
if not defined PY (
    python -c "import tomllib" >nul 2>nul
    if not errorlevel 1 set "PY=python"
)
if not defined PY (
    echo 找不到 Python，装不了技能。
    echo 直接双击「1-双击启动.bat」照样能用，只是看图表得自己看。
    pause
    exit /b 1
)

rem 交给 install.py：它负责探测装了哪些 agent、逐个问、装到对应目录。
rem 不假设只有 WorkBuddy——QClaw、Claude Code 这些也会被认出来。
"%PY%" "skill\install.py" %*
echo.
pause
endlocal
