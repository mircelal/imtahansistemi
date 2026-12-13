# bilgi — Android release AAB (Google Play market formatı)
# Istifade:
#   .\scripts\build-android-aab.ps1 -ApiBase https://bilik.sayt.cam
#   .\scripts\build-android-aab.ps1 -ApiBase https://bilik.sayt.cam -NoBump

param(
    [string]$ApiBase = "https://bilik.sayt.cam",
    [switch]$NoBump
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$ApiHostLabel = ($ApiBase -replace '^https?://', '').TrimEnd('/') -replace '[\\/:*?"<>|]', '_'

Write-Host "bilgi — Android App Bundle (Google Play)" -ForegroundColor Cyan
Write-Host "API: $ApiBase" -ForegroundColor Gray
Write-Host "Imza: BILIK_ANDROID_SIGNING=play" -ForegroundColor Gray
Write-Host ""

Write-Host "==> Play upload imza yoxlanilir" -ForegroundColor Cyan
$null = & "$PSScriptRoot\ensure-play-signing.ps1"
Write-Host ""

if (-not $NoBump) {
    Write-Host "==> versionCode artirilir (pubspec +1)" -ForegroundColor Cyan
    & "$PSScriptRoot\bump-build-number.ps1"
} else {
    $pubspec = Get-Content (Join-Path $Root "pubspec.yaml") -Raw
    if ($pubspec -match '(?m)^version:\s*(.+)$') {
        Write-Host "Versiya saxlanilir: $($Matches[1].Trim())" -ForegroundColor Gray
    }
}
Write-Host ""

$pubspec = Get-Content (Join-Path $Root "pubspec.yaml") -Raw
$version = "0.0.0"
$versionCode = "0"
if ($pubspec -match '(?m)^version:\s*(\d+)\.(\d+)\.(\d+)\+(\d+)') {
    $version = "$($Matches[1]).$($Matches[2]).$($Matches[3])"
    $versionCode = $Matches[4]
}
$versionTag = if ($versionCode -ne "0") { "${version}+${versionCode}" } else { $version }
$versionFileTag = $versionTag -replace '\+', '_'
Write-Host "Versiya: $versionTag (versionCode=$versionCode)" -ForegroundColor Gray
Write-Host ""

flutter pub get
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$prevSigning = $env:BILIK_ANDROID_SIGNING
$env:BILIK_ANDROID_SIGNING = "play"
try {
    Write-Host "==> flutter build appbundle --release" -ForegroundColor Cyan
    flutter build appbundle --release --dart-define=API_BASE=$ApiBase
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} finally {
    if ($null -eq $prevSigning) {
        Remove-Item Env:BILIK_ANDROID_SIGNING -ErrorAction SilentlyContinue
    } else {
        $env:BILIK_ANDROID_SIGNING = $prevSigning
    }
}

$flutterAab = Join-Path $Root "build\app\outputs\bundle\release\app-release.aab"
if (-not (Test-Path $flutterAab)) {
    throw "AAB tapilmadi: $flutterAab"
}

$outDir = Join-Path $Root "aab_output"
New-Item -ItemType Directory -Force -Path $outDir | Out-Null
$destName = "bilgi_${ApiHostLabel}_v${versionFileTag}.aab"
$dest = Join-Path $outDir $destName
Copy-Item -Path $flutterAab -Destination $dest -Force

$latest = Join-Path $outDir "bilgi-latest.aab"
Copy-Item -Path $flutterAab -Destination $latest -Force

$sizeMb = [math]::Round((Get-Item $dest).Length / 1MB, 2)

Write-Host ""
Write-Host "Hazirdir (Play Market AAB):" -ForegroundColor Green
Write-Host "  $dest ($sizeMb MB)"
Write-Host "  Latest: $latest"
Write-Host ""
Write-Host "Play Console → Testing / Production → Create release → Upload AAB" -ForegroundColor Gray
exit 0
