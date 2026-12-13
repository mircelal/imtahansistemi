# Bilik — Android release APK
# Istifade:
#   .\scripts\build-android-apk.ps1 -ApiBase https://bilik.sayt.cam
#   .\scripts\build-android-apk.ps1 -ApiBase http://127.0.0.1:8000 -NoBump

param(
    [string]$ApiBase = "https://bilik.sayt.cam",
    [switch]$NoBump
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

Write-Host "Bilik — Android APK" -ForegroundColor Cyan
Write-Host "API: $ApiBase" -ForegroundColor Gray
Write-Host ""

if (-not $NoBump) {
    Write-Host "==> Build nomresi artirilir" -ForegroundColor Cyan
    & "$PSScriptRoot\bump-build-number.ps1"
}

flutter pub get
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "==> flutter build apk --release" -ForegroundColor Cyan
flutter build apk --release --dart-define=API_BASE=$ApiBase
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$apkSrc = Join-Path $Root "build\app\outputs\flutter-apk\app-release.apk"
if (-not (Test-Path $apkSrc)) {
    throw "APK tapilmadi: $apkSrc"
}

$pubspec = Get-Content (Join-Path $Root "pubspec.yaml") -Raw
$ver = "unknown"
if ($pubspec -match '(?m)^version:\s*(.+)$') { $ver = $Matches[1].Trim() -replace '\+', '_' }

$hostLabel = ($ApiBase -replace '^https?://', '').TrimEnd('/') -replace '[^\w.\-]+', '_'
$outDir = Join-Path $Root "apk_output"
New-Item -ItemType Directory -Force -Path $outDir | Out-Null
$stamp = Get-Date -Format "yyyyMMdd-HHmm"
$destName = "Bilik_${ver}_${hostLabel}_$stamp.apk"
$dest = Join-Path $outDir $destName
Copy-Item $apkSrc $dest -Force

$latest = Join-Path $outDir "Bilik-latest.apk"
Copy-Item $apkSrc $latest -Force

Write-Host ""
Write-Host "APK: $dest" -ForegroundColor Green
Write-Host "Latest: $latest" -ForegroundColor DarkGray
exit 0
