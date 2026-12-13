$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..
Write-Host "flutter pub get..." -ForegroundColor Cyan
flutter pub get
exit $LASTEXITCODE
