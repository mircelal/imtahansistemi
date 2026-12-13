# Bilik sagird app — Windows / Chrome
# Istifade:
#   .\scripts\run-windows.ps1 -ApiBase https://bilik.sayt.cam
#   .\scripts\run-windows.ps1 -ApiBase http://127.0.0.1:8000
#   .\scripts\run-windows.ps1 -ApiBase https://bilik.sayt.cam -Device chrome

param(
    [string]$ApiBase = "https://bilik.sayt.cam",
    [ValidateSet("windows", "chrome")]
    [string]$Device = "windows"
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..

if ($Device -eq "windows") {
    . "$PSScriptRoot\ensure-nuget.ps1" -ProjectRoot (Get-Location)
}

# Kohne student_app prosesini bagla (Windows file lock)
Get-Process -Name student_app -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue

Write-Host "Bilik — $Device" -ForegroundColor Cyan
Write-Host "API: $ApiBase" -ForegroundColor Gray
Write-Host ""

flutter pub get
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

flutter run -d $Device --dart-define=API_BASE=$ApiBase
exit $LASTEXITCODE
