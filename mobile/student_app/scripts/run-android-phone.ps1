# Bilik — USB telefon: APK qurasdir + flutter run
param(
    [string]$ApiBase = "https://bilik.sayt.cam",
    [switch]$UninstallFirst,
    [switch]$NoBump
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$PackageId = "az.imtahansistemi.student_app"

Write-Host "Bilik — Telefon USB" -ForegroundColor Cyan
Write-Host "API: $ApiBase" -ForegroundColor Gray
Write-Host ""

$sdk = $env:ANDROID_HOME
if (-not $sdk) { $sdk = $env:ANDROID_SDK_ROOT }
if (-not $sdk) { $sdk = Join-Path $env:LOCALAPPDATA "Android\Sdk" }
$adb = Join-Path $sdk "platform-tools\adb.exe"
if (-not (Test-Path $adb)) {
    throw "adb tapilmadi: $adb"
}

$devices = & $adb devices | Where-Object { $_ -match "^\S+\s+device$" }
if (-not $devices) {
    throw "USB telefon tapilmadi. USB debugging aciq olsun."
}
Write-Host "Cihazlar:" -ForegroundColor Gray
$devices | ForEach-Object { Write-Host "  $_" }

if ($UninstallFirst) {
    Write-Host "==> Kohne paket silinir: $PackageId" -ForegroundColor Yellow
    & $adb uninstall $PackageId 2>$null | Out-Null
}

if (-not $NoBump) {
    & "$PSScriptRoot\bump-build-number.ps1"
}

flutter pub get
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "==> flutter run -d (android)" -ForegroundColor Cyan
flutter run --dart-define=API_BASE=$ApiBase
exit $LASTEXITCODE
