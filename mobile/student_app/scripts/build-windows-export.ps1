# Bilik — Windows release export (exe paketi)
# Istifade: .\scripts\build-windows-export.ps1 -ApiBase https://bilik.sayt.cam

param(
    [string]$ApiBase = "https://bilik.sayt.cam",
    [switch]$NoBump
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

. "$PSScriptRoot\ensure-nuget.ps1" -ProjectRoot $Root

Get-Process -Name student_app -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue

if (-not $NoBump) {
    Write-Host "==> Build nomresi artirilir" -ForegroundColor Cyan
    & "$PSScriptRoot\bump-build-number.ps1"
}

Write-Host "==> flutter build windows --release" -ForegroundColor Cyan
Write-Host "API: $ApiBase" -ForegroundColor Gray
flutter pub get
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

flutter build windows --release --dart-define=API_BASE=$ApiBase
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$built = Join-Path $Root "build\windows\x64\runner\Release"
if (-not (Test-Path $built)) {
    throw "Release qovlugu tapilmadi: $built"
}

$stamp = Get-Date -Format "yyyyMMdd-HHmm"
$outRoot = Join-Path $Root "export\windows"
$outDir = Join-Path $outRoot "Bilik-$stamp"
New-Item -ItemType Directory -Force -Path $outDir | Out-Null

Write-Host "==> Export: $outDir" -ForegroundColor Cyan
Copy-Item -Path (Join-Path $built "*") -Destination $outDir -Recurse -Force

$latest = Join-Path $outRoot "latest"
if (Test-Path $latest) { Remove-Item $latest -Recurse -Force }
Copy-Item -Path $outDir -Destination $latest -Recurse -Force

Write-Host ""
Write-Host "Hazir: $outDir" -ForegroundColor Green
Write-Host "Exe:   $(Join-Path $outDir 'student_app.exe')" -ForegroundColor Green
Write-Host "Latest: $latest" -ForegroundColor DarkGray
exit 0
