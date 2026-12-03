@echo off
cd /d "%~dp0"

set "PYW="
for /d %%d in ("%USERPROFILE%\.workbuddy\binaries\python\versions\*") do (
    if exist "%%~d\pythonw.exe" set "PYW=%%~d\pythonw.exe"
)
if not defined PYW set "PYW=pythonw.exe"

start "" "%PYW%" "launcher.py"
exit
