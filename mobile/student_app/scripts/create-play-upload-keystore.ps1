# Bilik — bir dəfəlik Play Market upload keystore (JKS) yarat
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$androidDir = Join-Path $Root "android"
$keystorePath = Join-Path $androidDir "app\bilik-play-upload.jks"
$keyPropsPath = Join-Path $androidDir "key-play.properties"
$keyAlias = "bilik-play"
$dname = "CN=Bilik Play Upload, OU=Mobile, O=Imtahan Sistemi, L=Baku, ST=Baku, C=AZ"

if (Test-Path $keystorePath) {
    Write-Host "Play JKS artiq var: $keystorePath" -ForegroundColor Yellow
    Write-Host "Yeniden yaratmaq Play Console upload key-ini qirir. Dayandirildi." -ForegroundColor Red
    exit 1
}

function Find-Keytool {
    $keytoolCandidates = @()
    if ($env:JAVA_HOME) { $keytoolCandidates += (Join-Path $env:JAVA_HOME "bin\keytool.exe") }
    $keytoolCandidates += @(
        "C:\Program Files\Android\Android Studio\jbr\bin\keytool.exe",
        "C:\Program Files\Android\Android Studio\jre\bin\keytool.exe"
    )
    foreach ($laragonRoot in @("C:\laragon", "D:\laragon", "$env:USERPROFILE\laragon")) {
        $laragonJava = Join-Path $laragonRoot "bin\java"
        if (Test-Path $laragonJava) {
            Get-ChildItem $laragonJava -Recurse -Filter "keytool.exe" -ErrorAction SilentlyContinue |
                ForEach-Object { $keytoolCandidates += $_.FullName }
        }
    }
    $keytoolCandidates += "keytool"
    foreach ($c in $keytoolCandidates) {
        if (-not $c) { continue }
        if ($c -eq "keytool") {
            if (Get-Command keytool -ErrorAction SilentlyContinue) { return "keytool" }
            continue
        }
        if (Test-Path $c) { return $c }
    }
    return $null
}

$keytool = Find-Keytool
if (-not $keytool) { throw "keytool tapilmadi (Android Studio JBR ve ya JDK lazimdir)" }

Write-Host "==> Bilik Play upload keystore (bir defe)" -ForegroundColor Cyan
Write-Host "Package: az.imtahansistemi.student_app" -ForegroundColor Gray
Write-Host "Alias:   $keyAlias" -ForegroundColor Gray
Write-Host "Fayl:    android\app\bilik-play-upload.jks" -ForegroundColor Gray
Write-Host ""
Write-Host "Guclu unikal sifre secin. Onlari password manager / offline USB-da saxlayin." -ForegroundColor Yellow
Write-Host ""

$storeSecure = Read-Host "storePassword" -AsSecureString
$keySecure = Read-Host "keyPassword (Enter = store ile eyni)" -AsSecureString

function ConvertFrom-SecureStringPlain {
    param([System.Security.SecureString]$Secure)
    $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($Secure)
    try { return [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
}

$storePass = ConvertFrom-SecureStringPlain $storeSecure
$keyPass = ConvertFrom-SecureStringPlain $keySecure
if ([string]::IsNullOrWhiteSpace($keyPass)) { $keyPass = $storePass }
if ([string]::IsNullOrWhiteSpace($storePass) -or $storePass.Length -lt 8) {
    throw "storePassword en az 8 simvol olmalidir."
}

Write-Host ""
Write-Host "==> keytool -genkeypair" -ForegroundColor Cyan
& $keytool -genkeypair -v `
    -keystore $keystorePath `
    -alias $keyAlias `
    -keyalg RSA -keysize 2048 -validity 36500 `
    -storepass $storePass -keypass $keyPass `
    -dname $dname
if ($LASTEXITCODE -ne 0) {
    if (Test-Path $keystorePath) { Remove-Item $keystorePath -Force -ErrorAction SilentlyContinue }
    throw "keytool ugursuz oldu"
}

$propsContent = @"
storePassword=$storePass
keyPassword=$keyPass
keyAlias=$keyAlias
storeFile=app/bilik-play-upload.jks
"@.TrimEnd() + "`n"

[System.IO.File]::WriteAllText($keyPropsPath, $propsContent, [System.Text.UTF8Encoding]::new($false))
Write-Host "==> android\key-play.properties yazildi" -ForegroundColor Green

$outDir = Join-Path $Root "aab_output"
New-Item -ItemType Directory -Force -Path $outDir | Out-Null
$checklistPath = Join-Path $outDir "PLAY_KEY_BACKUP_CHECKLIST.txt"
$checklist = @"
Bilik — Play upload key BACKUP checklist
=========================================
Tarix: $(Get-Date -Format 'yyyy-MM-dd HH:mm')
Package: az.imtahansistemi.student_app
Alias: $keyAlias

SAXLA (en azi 2 yer — USB + password manager):
[ ] android\app\bilik-play-upload.jks
[ ] storePassword
[ ] keyPassword
[ ] keyAlias = $keyAlias
[ ] android\key-play.properties

ETME:
[ ] JKS / sifreleri git-e commit etme

Acar itdise: Play Console → App signing → Request upload key reset
"@
[System.IO.File]::WriteAllText($checklistPath, $checklist.TrimEnd() + "`n", [System.Text.UTF8Encoding]::new($false))

Write-Host ""
Write-Host "Hazirdir. INCI backup et — sonra Bilik-Play.bat ile AAB build." -ForegroundColor Green
Write-Host "  Checklist: $checklistPath" -ForegroundColor Cyan
if (Test-Path $checklistPath) { Start-Process notepad.exe $checklistPath }
if (Test-Path $outDir) { Start-Process explorer.exe $outDir }

$storePass = $null
$keyPass = $null
[GC]::Collect()
exit 0
