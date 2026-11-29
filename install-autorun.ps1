$ErrorActionPreference = "Stop"
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$vbsPath = Join-Path $scriptDir "start-bouncer.vbs"
$startupDir = [Environment]::GetFolderPath('Startup')
$shortcutPath = Join-Path $startupDir "irc-bouncer.lnk"

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "   IRC BOUNCER - WINDOWS AUTORUN INSTALLER" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "[*] Target launcher: $vbsPath"
Write-Host "[*] Startup folder:  $startupDir"

try {
    $wsh = New-Object -ComObject WScript.Shell
    $shortcut = $wsh.CreateShortcut($shortcutPath)
    $shortcut.TargetPath = "wscript.exe"
    $shortcut.Arguments = "`"$vbsPath`""
    $shortcut.WorkingDirectory = $scriptDir
    $shortcut.Description = "IRC Bouncer Silent Daemon"
    $shortcut.Save()

    Write-Host "[OK] Autorun shortcut created: $shortcutPath" -ForegroundColor Green
    Write-Host "[OK] irc-bouncer will now start automatically whenever your laptop is on / you log in." -ForegroundColor Green
} catch {
    Write-Host "[ERROR] Failed to create shortcut: $_" -ForegroundColor Red
}

Write-Host ""
Write-Host "[*] Launching irc-bouncer right now..."
Start-Process "cmd.exe" -ArgumentList "/c `"$scriptDir\start-bouncer.bat`"" -NoNewWindow -Wait
