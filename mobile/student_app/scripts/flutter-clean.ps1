$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot\..

Write-Host "Prosesler baglanir..." -ForegroundColor Yellow
Get-Process -Name student_app -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 1

Write-Host "flutter clean..." -ForegroundColor Cyan
flutter clean
Write-Host "flutter pub get..." -ForegroundColor Cyan
$ErrorActionPreference = "Stop"
flutter pub get
exit $LASTEXITCODE
