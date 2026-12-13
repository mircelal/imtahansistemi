# bilgi — Play upload imzasını yoxla (avtomatik yaratmır)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$androidDir = Join-Path $Root "android"
$keystorePath = Join-Path $androidDir "app\bilik-play-upload.jks"
$keyPropsPath = Join-Path $androidDir "key-play.properties"

$missing = @()
if (-not (Test-Path $keystorePath)) { $missing += "android\app\bilik-play-upload.jks" }
if (-not (Test-Path $keyPropsPath)) { $missing += "android\key-play.properties" }

if ($missing.Count -gt 0) {
    Write-Host ""
    Write-Host "Play upload imzasi tapilmadi — avtomatik YARADILMIR (acar itmesin)." -ForegroundColor Red
    Write-Host "Catismayan:" -ForegroundColor Yellow
    foreach ($m in $missing) { Write-Host "  - $m" }
    Write-Host ""
    Write-Host "Ne etmeli:" -ForegroundColor Cyan
    Write-Host "  1) Offline backup-dan JKS + key-play.properties-i berpa et"
    Write-Host "  2) Ilk defe: bilgi-Play-Keystore.bat ve ya .\scripts\create-play-upload-keystore.ps1"
    Write-Host ""
    throw "Play signing hazir deyil."
}

$props = Get-Content $keyPropsPath -Raw
if ($props -notmatch '(?m)^\s*storeFile\s*=\s*app/bilik-play-upload\.jks\s*$') {
    Write-Warning "key-play.properties storeFile gozlenilen deyil (app/bilik-play-upload.jks)."
}
if ($props -match 'CHANGE_ME_') {
    throw "key-play.properties hələ nümunə şifrəlidir. create-play-upload-keystore.ps1 işə salın."
}

Write-Host "Play upload keystore: OK ($keystorePath)" -ForegroundColor Green
return $keystorePath
