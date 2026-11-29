$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$startupDir = [Environment]::GetFolderPath('Startup')
$shortcutPath = Join-Path $startupDir "irc-bouncer.lnk"

Write-Host "============================================================" -ForegroundColor Yellow
Write-Host "   IRC BOUNCER - WINDOWS AUTORUN UNINSTALLER" -ForegroundColor Yellow
Write-Host "============================================================" -ForegroundColor Yellow
Write-Host ""

if (Test-Path $shortcutPath) {
    Remove-Item $shortcutPath -Force
    Write-Host "[OK] Removed autorun shortcut from Startup folder." -ForegroundColor Green
} else {
    Write-Host "[*] No autorun shortcut found in Startup folder."
}

Write-Host "[*] Stopping running daemon if active..."
Start-Process "cmd.exe" -ArgumentList "/c `"$scriptDir\stop-bouncer.bat`"" -NoNewWindow -Wait
