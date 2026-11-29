@echo off
title IRC Bouncer Daemon Launcher
cd /d "%~dp0"

echo ============================================================
echo   IRC BOUNCER DAEMON (Windows Background Runner)
echo ============================================================
echo.

if not exist "irc-bouncer.pid" goto :start_daemon

set /p BOUNCER_PID=<irc-bouncer.pid
tasklist /fi "PID eq %BOUNCER_PID%" 2>nul | findstr /i "%BOUNCER_PID%" >nul
if %ERRORLEVEL% EQU 0 (
    echo [*] irc-bouncer is already running in background (PID: %BOUNCER_PID%).
    echo [*] Run 'status-bouncer.bat' to inspect logs or 'stop-bouncer.bat' to stop.
    echo.
    timeout /t 3 >nul
    exit /b 0
)

:: PID file was stale
del "irc-bouncer.pid" >nul 2>&1

:start_daemon
echo [*] Starting irc-bouncer in silent background mode...
start "" wscript.exe "%~dp0start-bouncer.vbs"

timeout /t 2 /nobreak >nul

if exist "irc-bouncer.pid" (
    set /p NEW_PID=<irc-bouncer.pid
    echo [OK] irc-bouncer daemon successfully launched in background (PID: %NEW_PID%).
    echo [OK] Logs are actively streaming to: logs\bouncer-daemon.log
) else (
    echo [OK] Daemon launch triggered. Check logs\bouncer-daemon.log for status.
)

echo.
echo Use 'status-bouncer.bat' to check logs and 'stop-bouncer.bat' to stop.
timeout /t 3 >nul
