# Canli stack: git pull + Cloudflare compose rebuild.
# Self-hosted GitHub runner ve ya lokal Cursor bu skripti isledir.
$ErrorActionPreference = "Stop"

$RepoRoot = "C:\laragon\www\imtahansistemi"
$LogDir = Join-Path $RepoRoot "logs"
$LogFile = Join-Path $LogDir "live-deploy.log"
$LockFile = Join-Path $LogDir "live-deploy.lock"
$Git = "C:\Program Files\Git\cmd\git.exe"
$Docker = "C:\Program Files\Docker\Docker\resources\bin\docker.exe"
$ComposeArgs = @(
    "compose",
    "-f", "docker-compose.yml",
    "-f", "docker-compose.cloudflare.yml"
)

function Write-DeployLog {
    param([string]$Message)
    $line = "{0} {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Message
    Write-Output $line
    Add-Content -Path $LogFile -Value $line -Encoding UTF8
}

function Invoke-Checked {
    param(
        [string]$FilePath,
        [string[]]$ArgumentList
    )
    & $FilePath @ArgumentList
    if ($LASTEXITCODE -ne 0) {
        throw "$FilePath $($ArgumentList -join ' ') failed with exit $LASTEXITCODE"
    }
}

if (-not (Test-Path $RepoRoot)) {
    throw "Repo tapilmadi: $RepoRoot"
}
if (-not (Test-Path $Git)) {
    throw "Git tapilmadi: $Git"
}
if (-not (Test-Path $Docker)) {
    throw "Docker tapilmadi: $Docker"
}

New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

if (Test-Path $LockFile) {
    $lockAge = (Get-Date) - (Get-Item $LockFile).LastWriteTime
    if ($lockAge.TotalMinutes -lt 90) {
        throw "Deploy artiq isleyir. Lock: $LockFile"
    }
    Remove-Item $LockFile -Force
}

Set-Content -Path $LockFile -Value $PID -Encoding ASCII
try {
    Set-Location $RepoRoot
    Write-DeployLog "deploy start user=$env:USERNAME host=$env:COMPUTERNAME"

    $dockerOk = $false
    try {
        & $Docker info --format "{{.ServerVersion}}" | Out-Null
        $dockerOk = ($LASTEXITCODE -eq 0)
    } catch {
        $dockerOk = $false
    }
    if (-not $dockerOk) {
        throw "Docker Desktop islemir. Evvel Docker-i ac."
    }

    $branch = (& $Git rev-parse --abbrev-ref HEAD).Trim()
    if ($branch -ne "master") {
        throw "Canli deploy yalniz master ucundur. Indiki branch: $branch"
    }

    $dirty = & $Git status --porcelain --untracked-files=no
    if ($dirty) {
        throw "Lokal tracked deyisiklik var. Evvel commit/stash et, sonra deploy et.`n$dirty"
    }

    Invoke-Checked $Git @("fetch", "origin", "master")
    Invoke-Checked $Git @("pull", "--ff-only", "origin", "master")
    $head = (& $Git rev-parse --short HEAD).Trim()
    Write-DeployLog "git ready $head"

    Invoke-Checked $Docker ($ComposeArgs + @("up", "--build", "-d"))
    Write-DeployLog "compose up --build -d done"

    $healthy = $false
    for ($i = 1; $i -le 30; $i++) {
        try {
            $local = Invoke-WebRequest -Uri "http://127.0.0.1:3003/health" -UseBasicParsing -TimeoutSec 10
            if ($local.StatusCode -eq 200) {
                $healthy = $true
                break
            }
        } catch {
            Start-Sleep -Seconds 5
        }
    }
    if (-not $healthy) {
        throw "Lokal health ugursuz: http://127.0.0.1:3003/health"
    }

    $publicOk = $false
    try {
        $public = Invoke-WebRequest -Uri "https://bilik.sayt.cam/health" -UseBasicParsing -TimeoutSec 20
        $publicOk = ($public.StatusCode -eq 200)
    } catch {
        $publicOk = $false
    }

    Write-DeployLog "health local=200 public=$(if ($publicOk) { '200' } else { 'fail' }) commit=$head"
    if (-not $publicOk) {
        throw "Lokal stack ayaga qalxdi, amma https://bilik.sayt.cam/health cavab vermedi"
    }

    Write-DeployLog "deploy ok"
    Write-Output "LIVE_DEPLOY_OK $head"
} catch {
    Write-DeployLog "deploy fail: $($_.Exception.Message)"
    throw
} finally {
    if (Test-Path $LockFile) {
        Remove-Item $LockFile -Force
    }
}
