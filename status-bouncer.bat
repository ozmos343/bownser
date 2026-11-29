@echo off
title IRC Bouncer Daemon Status
cd /d "%~dp0"

echo ============================================================
echo   IRC BOUNCER DAEMON STATUS
echo ============================================================
echo.

if not exist "irc-bouncer.pid" goto :not_running

set /p BOUNCER_PID=<irc-bouncer.pid
tasklist /fi "PID eq %BOUNCER_PID%" 2>nul | findstr /i "%BOUNCER_PID%" >nul
if %ERRORLEVEL% NEQ 0 goto :stale_pid

echo [STATUS] ACTIVE and RUNNING (PID: %BOUNCER_PID%)
powershell -NoProfile -Command "$p = Get-Process -Id %BOUNCER_PID% -ErrorAction SilentlyContinue; if ($p) { Write-Host ('Memory: {0:N2} MB | Started: {1}' -f ($p.WorkingSet64 / 1MB), $p.StartTime) }"
goto :show_logs

:stale_pid
echo [STATUS] NOT RUNNING (cleaned up stale PID file)
del "irc-bouncer.pid" >nul 2>&1
goto :show_logs

:not_running
echo [STATUS] NOT RUNNING

:show_logs
echo.
echo ------------------------------------------------------------
echo   RECENT DAEMON LOGS (logs\bouncer-daemon.log)
echo ------------------------------------------------------------
powershell -NoProfile -Command "if (Test-Path 'logs\bouncer-daemon.log') { Get-Content 'logs\bouncer-daemon.log' -Tail 15 } else { Write-Host 'No log file found yet.' }"
echo.
echo ============================================================
pause
