# pubspec.yaml version: X.Y.Z+N  →  N+1
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$pubspecPath = Join-Path $Root "pubspec.yaml"

$pubspec = Get-Content $pubspecPath -Raw
if ($pubspec -notmatch '(?m)^version:\s*(\d+)\.(\d+)\.(\d+)\+(\d+)') {
    Write-Error "pubspec.yaml version formati: X.Y.Z+N"
}

$major = [int]$Matches[1]
$minor = [int]$Matches[2]
$patch = [int]$Matches[3]
$build = [int]$Matches[4] + 1
$fullVersion = "$major.$minor.$patch+$build"

$pubspecNew = ($pubspec -replace '(?m)^version:\s*.+$', "version: $fullVersion").TrimEnd() + "`n"
[System.IO.File]::WriteAllText($pubspecPath, $pubspecNew, [System.Text.UTF8Encoding]::new($false))

Write-Host "Build: $fullVersion" -ForegroundColor Green
return $fullVersion
