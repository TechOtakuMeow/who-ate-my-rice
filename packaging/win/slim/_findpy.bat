@echo off
rem Shared Python discovery for the slim package.
rem Called by the other .bat files; it must NOT use setlocal, because the
rem caller needs PY afterwards. Keep in sync with launcher.py:find_python().

set "PY="

rem 1) Python bundled with WorkBuddy. "versions\current" is a text file holding
rem    the active version name, so trust it first: after an upgrade the old
rem    version folder is usually gone. Every candidate is executed once, because
rem    a half-removed install can leave python.exe behind but broken.
set "PYCUR="
if exist "%USERPROFILE%\.workbuddy\binaries\python\versions\current" set /p PYCUR=<"%USERPROFILE%\.workbuddy\binaries\python\versions\current"
if defined PYCUR if exist "%USERPROFILE%\.workbuddy\binaries\python\versions\%PYCUR%\python.exe" (
    "%USERPROFILE%\.workbuddy\binaries\python\versions\%PYCUR%\python.exe" -c "import tomllib" >nul 2>nul
    if not errorlevel 1 set "PY=%USERPROFILE%\.workbuddy\binaries\python\versions\%PYCUR%\python.exe"
)
for /d %%d in ("%USERPROFILE%\.workbuddy\binaries\python\versions\*") do (
    if not defined PY if exist "%%~d\python.exe" (
        "%%~d\python.exe" -c "import tomllib" >nul 2>nul
        if not errorlevel 1 set "PY=%%~d\python.exe"
    )
)

rem 2) Python bundled with DeepSeekHarness: copied to DSH_HOME on first use.
set "DSHHOME=%DSH_HOME%"
if not defined DSHHOME set "DSHHOME=%USERPROFILE%\.dsh"
set "DSHPY=%DSHHOME%\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
if not defined PY if exist "%DSHPY%" (
    "%DSHPY%" -c "import tomllib" >nul 2>nul
    if not errorlevel 1 set "PY=%DSHPY%"
)

rem 3) DSH installed but its runtime was never copied out: use the payload that
rem    ships inside the install folder, located via the uninstall registry key.
if not defined PY call :dsh_payload

rem 4) python on PATH. The Microsoft Store stub can be found by "where" but
rem    cannot run, so execute a real test instead of trusting the lookup.
if not defined PY (
    python -c "import tomllib" >nul 2>nul
    if not errorlevel 1 set "PY=python"
)

rem 5) last resort: any python can at least run launcher.py, which resolves again
if not defined PY (
    python -c "import sys" >nul 2>nul
    if not errorlevel 1 set "PY=python"
)

exit /b 0

:dsh_payload
for %%R in ("HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall" "HKLM\Software\Microsoft\Windows\CurrentVersion\Uninstall") do (
    for /f "usebackq delims=" %%K in (`reg query %%R /s /f "DeepSeek" /d 2^>nul ^| findstr /b /c:"HKEY_"`) do (
        for /f "tokens=2,*" %%A in ('reg query "%%K" /v InstallLocation 2^>nul ^| findstr /i "REG_SZ"') do (
            if exist "%%B\resources\runtime\primary-runtime\dependencies\python\python.exe" (
                "%%B\resources\runtime\primary-runtime\dependencies\python\python.exe" -c "import tomllib" >nul 2>nul
                if not errorlevel 1 set "PY=%%B\resources\runtime\primary-runtime\dependencies\python\python.exe"
            )
        )
    )
)
exit /b 0
