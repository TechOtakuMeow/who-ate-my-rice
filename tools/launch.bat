@echo off
rem 这个入口在 tools/ 下，工作目录回到仓库根再启动 src/launcher.py
cd /d "%~dp0.."

rem 1) WorkBuddy bundled Python. "versions\current" is a text file holding the
rem    active version name, so trust it first, then fall back to any version dir.
set "PYW="
set "PYCUR="
if exist "%USERPROFILE%\.workbuddy\binaries\python\versions\current" set /p PYCUR=<"%USERPROFILE%\.workbuddy\binaries\python\versions\current"
if defined PYCUR if exist "%USERPROFILE%\.workbuddy\binaries\python\versions\%PYCUR%\pythonw.exe" (
    set "PYW=%USERPROFILE%\.workbuddy\binaries\python\versions\%PYCUR%\pythonw.exe"
)
for /d %%d in ("%USERPROFILE%\.workbuddy\binaries\python\versions\*") do (
    if not defined PYW if exist "%%~d\pythonw.exe" set "PYW=%%~d\pythonw.exe"
)

rem 2) DeepSeekHarness primary runtime (Python 3.12), copied to DSH_HOME on first use.
set "DSHHOME=%DSH_HOME%"
if not defined DSHHOME set "DSHHOME=%USERPROFILE%\.dsh"
set "DSHPW=%DSHHOME%\dsh-runtimes\dsh-primary-runtime\dependencies\python\pythonw.exe"
if not defined PYW if exist "%DSHPW%" set "PYW=%DSHPW%"

if not defined PYW set "PYW=pythonw.exe"

start "" "%PYW%" "src\launcher.py"
exit
