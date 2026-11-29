@echo off
title IRC Bouncer Daemon
cd /d "%~dp0"

echo ============================================================
echo   IRC BOUNCER DAEMON (Direct Runner)
echo ============================================================
echo.

:: Check python
where python >nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo [ERROR] Python was not found in your PATH.
    echo Please make sure Python 3.11+ is installed.
    pause
    exit /b 1
)

echo [*] Starting bouncer with live output...
python main.py --verbose

if %ERRORLEVEL% NEQ 0 (
    echo.
    echo [!] Bouncer stopped or encountered an error.
    pause
)
