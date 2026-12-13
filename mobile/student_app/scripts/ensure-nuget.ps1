# NuGet.exe PATH — Flutter Windows CMake pluginləri üçün
param(
    [string]$ProjectRoot = (Split-Path -Parent $PSScriptRoot)
)

$ErrorActionPreference = "Stop"

function Test-NugetOnPath {
    $cmd = Get-Command nuget.exe -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $cmd = Get-Command nuget -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    return $null
}

$existing = Test-NugetOnPath
if ($existing) {
    Write-Host "NuGet: $existing" -ForegroundColor DarkGray
    return $existing
}

$candidates = @(
    (Join-Path $ProjectRoot "tools\nuget\nuget.exe"),
    (Join-Path $env:USERPROFILE "Documents\nuget\nuget.exe"),
    (Join-Path $env:USERPROFILE "nuget\nuget.exe"),
    (Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Links\nuget.exe")
)

$found = $null
foreach ($path in $candidates) {
    if (Test-Path $path) {
        $found = (Resolve-Path $path).Path
        break
    }
}

if (-not $found) {
    $toolsDir = Join-Path $ProjectRoot "tools\nuget"
    New-Item -ItemType Directory -Force -Path $toolsDir | Out-Null
    $dest = Join-Path $toolsDir "nuget.exe"
    $url = "https://dist.nuget.org/win-x86-commandline/v6.0.0/nuget.exe"
    Write-Host "NuGet endirilir..." -ForegroundColor Yellow
    Invoke-WebRequest -Uri $url -OutFile $dest -UseBasicParsing
    $found = $dest
}

$nugetDir = Split-Path -Parent $found
if ($env:Path -notlike "*$nugetDir*") {
    $env:Path = "$nugetDir;$env:Path"
}
Write-Host "NuGet PATH: $found" -ForegroundColor DarkGray
return $found
