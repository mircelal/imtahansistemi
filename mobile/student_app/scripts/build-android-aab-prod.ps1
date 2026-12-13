# bilgi — Play AAB (canli API: bilik.sayt.cam)
# Istifade: .\scripts\build-android-aab-prod.ps1
# Bir tik: bilgi-Play.bat (repo koku ve ya mobile\student_app)

param(
    [switch]$NoBump
)

$ErrorActionPreference = "Stop"
$params = @{ ApiBase = "https://bilik.sayt.cam" }
if ($NoBump) { $params.NoBump = $true }

& "$PSScriptRoot\build-android-aab.ps1" @params
exit $LASTEXITCODE
