@echo off
title Stop IRC Bouncer Daemon
cd /d "%~dp0"

echo ============================================================
echo   STOPPING IRC BOUNCER DAEMON
echo ============================================================
echo.

if not exist "irc-bouncer.pid" goto :kill_by_name

set /p BOUNCER_PID=<irc-bouncer.pid
echo [*] Terminating irc-bouncer (PID: %BOUNCER_PID%)...
taskkill /F /PID %BOUNCER_PID% >nul 2>&1
del "irc-bouncer.pid" >nul 2>&1
echo [OK] irc-bouncer process stopped.
goto :done

:kill_by_name
echo [*] No PID file found. Checking for any running pythonw processes with main.py...
powershell -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*main.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force; Write-Host ('Stopped PID: ' + $_.ProcessId) }"

:done
echo.
timeout /t 2 >nul
