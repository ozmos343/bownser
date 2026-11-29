@echo off
title Install IRC Bouncer Windows Autorun
cd /d "%~dp0"

echo ============================================================
echo   IRC BOUNCER - WINDOWS AUTORUN INSTALLER
echo ============================================================
echo.

echo [*] Registering in Windows Current User Startup Registry...
powershell -NoProfile -Command "Set-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -Name 'IrcBouncer' -Value ('wscript.exe \"' + (Join-Path '%~dp0' 'start-bouncer.vbs') + '\"')"

if %ERRORLEVEL% EQU 0 (
    echo [OK] Registered in Windows Registry (HKCU\Software\Microsoft\Windows\CurrentVersion\Run).
    echo [OK] irc-bouncer will now start automatically whenever Windows starts or you log in.
) else (
    echo [ERROR] Failed to register autorun in Windows Registry.
)

echo.
echo [*] Starting irc-bouncer right now in background...
call "%~dp0start-bouncer.bat"

echo.
echo ============================================================
echo   Installation Complete!
echo ============================================================
echo.
pause
