# Synchronize changes from VS Code workspace into OpenClaw Gateway workspace
$Source = "$PSScriptRoot\*"
$Destination = "\\wsl$\OpenClawGateway\home\openclaw\.openclaw\workspace\"

Write-Host "Syncing files to OpenClaw ($Destination)..." -ForegroundColor Cyan
Copy-Item -Path $Source -Destination $Destination -Recurse -Force -Exclude ".git", "*.log"
Write-Host "Sync complete! OpenClaw workspace is up to date." -ForegroundColor Green
