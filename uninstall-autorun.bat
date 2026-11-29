@echo off
title Uninstall IRC Bouncer Windows Autorun
cd /d "%~dp0"

echo ============================================================
echo   IRC BOUNCER - WINDOWS AUTORUN UNINSTALLER
echo ============================================================
echo.

echo [*] Removing autorun entry from Windows Registry...
powershell -NoProfile -Command "Remove-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -Name 'IrcBouncer' -ErrorAction SilentlyContinue"

echo [OK] Removed from Windows Registry autorun list.
echo.
echo [*] Stopping running daemon if active...
call "%~dp0stop-bouncer.bat"

echo.
echo [OK] irc-bouncer autorun has been uninstalled.
echo.
pause
