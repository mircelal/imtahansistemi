# Canli stack: backup, git pull, Cloudflare compose rebuild, B2C flag.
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

function Invoke-LiveBackup {
    $stamp = Get-Date -Format "yyyyMMdd-HHmmss"
    $backupRoot = Join-Path $RepoRoot "backups\predeploy-$stamp"
    New-Item -ItemType Directory -Force -Path $backupRoot | Out-Null

    Write-DeployLog "HOST=$env:COMPUTERNAME OS=$([System.Environment]::OSVersion.VersionString)"
    Write-DeployLog "LIVE_HEAD=$(& $Git rev-parse HEAD)"
    $scriptHash = (Get-FileHash -LiteralPath (Join-Path $RepoRoot "scripts\live-deploy.ps1") -Algorithm SHA256).Hash
    Write-DeployLog "LIVE_DEPLOY_SHA256=$scriptHash"
    Write-DeployLog "DOCKER=$(& $Docker info --format '{{.ServerVersion}}')"

    $pgId = (& $Docker @ComposeArgs ps -q postgres).Trim()
    $minioId = (& $Docker @ComposeArgs ps -q minio).Trim()
    if (-not $pgId) { throw "postgres konteyneri islemir" }
    if (-not $minioId) { throw "minio konteyneri islemir" }

    Write-DeployLog "POSTGRES=$(& $Docker exec $pgId postgres --version)"
    try { Write-DeployLog "PYTHON=$(& $Docker @ComposeArgs exec -T backend python --version)" } catch { Write-DeployLog "PYTHON=unavailable" }
    try { Write-DeployLog "NODE=$(& $Docker @ComposeArgs exec -T frontend node --version)" } catch { Write-DeployLog "NODE=unavailable" }
    $flutterCmd = Get-Command flutter -ErrorAction SilentlyContinue
    if ($flutterCmd) { Write-DeployLog "FLUTTER=$($flutterCmd.Source)" } else { Write-DeployLog "FLUTTER=host-da yoxdur" }

    try {
        $alembic = & $Docker @ComposeArgs exec -T backend alembic current
        Write-DeployLog "ALEMBIC_BEFORE=$alembic"
    } catch {
        Write-DeployLog "ALEMBIC_BEFORE=unavailable"
    }

    $tableSql = Join-Path $backupRoot "preflight-table.sql"
    "SELECT CASE WHEN to_regclass('public.exam_sale_applications') IS NULL THEN 'NO_TABLE' ELSE 'HAS_TABLE' END;" |
        Set-Content -Path $tableSql -Encoding ASCII
    Invoke-Checked $Docker @("cp", $tableSql, "${pgId}:/tmp/preflight-table.sql")
    $tableState = (& $Docker exec $pgId sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tA -f /tmp/preflight-table.sql' | Out-String).Trim()
    if ($LASTEXITCODE -ne 0 -or -not $tableState) { throw "duplicate preflight table check failed" }
    $dup = "NO_TABLE"
    if ($tableState -eq "HAS_TABLE") {
        $dupSql = Join-Path $backupRoot "preflight-dupes.sql"
        @'
SELECT COUNT(*)::text FROM (
  SELECT 1
  FROM exam_sale_applications
  WHERE status = 'confirmed'
  GROUP BY student_id, exam_id
  HAVING COUNT(*) > 1
) d;
'@ | Set-Content -Path $dupSql -Encoding ASCII
        Invoke-Checked $Docker @("cp", $dupSql, "${pgId}:/tmp/preflight-dupes.sql")
        $dup = (& $Docker exec $pgId sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tA -f /tmp/preflight-dupes.sql' | Out-String).Trim()
        if ($LASTEXITCODE -ne 0 -or -not $dup) { throw "duplicate preflight failed" }
    } elseif ($tableState -ne "NO_TABLE") {
        throw "duplicate preflight unexpected result"
    }
    Write-DeployLog "CONFIRMED_DUPES=$dup"
    if ($dup -ne "NO_TABLE" -and $dup -ne "0") {
        throw "0057 dayandi: confirmed duplicate sayi $dup. Melumat deyisdirilmedi."
    }

    Invoke-Checked $Docker @("exec", $pgId, "sh", "-c", 'pg_dump -Fc -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f /tmp/predeploy.dump')
    $dumpPath = Join-Path $backupRoot "postgres.dump"
    Invoke-Checked $Docker @("cp", "${pgId}:/tmp/predeploy.dump", $dumpPath)
    $dumpSize = (Get-Item $dumpPath).Length
    Write-DeployLog "PG_DUMP_BYTES=$dumpSize"
    if ($dumpSize -lt 10240) { throw "postgres backup cox kicikdir: $dumpSize" }

    $dumpList = & $Docker exec $pgId pg_restore --list /tmp/predeploy.dump
    if ($LASTEXITCODE -ne 0) { throw "pg_restore --list failed" }
    $dumpTables = @($dumpList | Where-Object { $_ -match " TABLE public " }).Count
    Write-DeployLog "DUMP_PUBLIC_TABLES=$dumpTables"
    if ($dumpTables -lt 1) { throw "yeni backup icinde public table yoxdur" }

    $countSql = Join-Path $backupRoot "restore-count.sql"
    "SELECT count(*)::text FROM pg_catalog.pg_tables WHERE schemaname = 'public';" |
        Set-Content -Path $countSql -Encoding ASCII
    Invoke-Checked $Docker @("cp", $countSql, "${pgId}:/tmp/restore-count.sql")

    Invoke-Checked $Docker @("exec", $pgId, "sh", "-c", 'dropdb -U "$POSTGRES_USER" --if-exists imtahan_restore_verify && createdb -U "$POSTGRES_USER" imtahan_restore_verify')
    & $Docker exec $pgId sh -c 'pg_restore -U "$POSTGRES_USER" -d imtahan_restore_verify --no-owner /tmp/predeploy.dump'
    $restoreExit = $LASTEXITCODE
    Write-DeployLog "PG_RESTORE_EXIT=$restoreExit"

    $restoreTables = (& $Docker exec $pgId sh -c 'psql -U "$POSTGRES_USER" -d imtahan_restore_verify -tA -f /tmp/restore-count.sql' | Out-String).Trim()
    Write-DeployLog "RESTORE_PUBLIC_TABLES=$restoreTables"
    if ([string]::IsNullOrWhiteSpace($restoreTables)) { throw "restore table count null oldu" }
    if ([int]$restoreTables -lt 1) { throw "restore test failed: public table yoxdur" }
    if ([int]$restoreTables -ne [int]$dumpTables) {
        throw "snapshot table sayi uygun gelmedi dump=$dumpTables restore=$restoreTables"
    }
    if ($restoreExit -gt 1) { throw "pg_restore failed with exit $restoreExit" }
    Invoke-Checked $Docker @("exec", $pgId, "sh", "-c", 'dropdb -U "$POSTGRES_USER" --if-exists imtahan_restore_verify')
    Write-DeployLog "RESTORE_TEST=ok"

    $minioDir = Join-Path $backupRoot "minio"
    New-Item -ItemType Directory -Force -Path $minioDir | Out-Null
    Invoke-Checked $Docker @("cp", "${minioId}:/data/.", $minioDir)
    $minioBytes = (Get-ChildItem $minioDir -Recurse -File -ErrorAction SilentlyContinue | Measure-Object -Property Length -Sum).Sum
    if (-not $minioBytes) { $minioBytes = 0 }
    Write-DeployLog "MINIO_BACKUP_BYTES=$minioBytes"

    if (-not (Test-Path (Join-Path $RepoRoot ".env"))) { throw ".env tapilmadi" }
    Copy-Item (Join-Path $RepoRoot ".env") (Join-Path $backupRoot "env.copy")
    Write-DeployLog "ENV_BACKUP_BYTES=$((Get-Item (Join-Path $backupRoot 'env.copy')).Length)"
    if (Test-Path (Join-Path $RepoRoot "cloudflared")) {
        Copy-Item (Join-Path $RepoRoot "cloudflared") (Join-Path $backupRoot "cloudflared") -Recurse
        Write-DeployLog "CLOUDFLARED_BACKUP=ok"
    }
    Write-DeployLog "BACKUP_DIR=$backupRoot"
    Write-DeployLog "PREDEPLOY_BACKUP_OK"
}

function Set-EnvFlag {
    param([string[]]$Src, [string]$Key)
    $found = $false
    $next = foreach ($line in $Src) {
        if ($line -match "^$Key=") { $found = $true; "$Key=true" } else { $line }
    }
    if (-not $found) { $next = @($next) + "$Key=true" }
    return [string[]]$next
}

function Ensure-LiveSalesFlags {
    $envPath = Join-Path $RepoRoot ".env"
    if (-not (Test-Path $envPath)) { throw ".env tapilmadi" }
    $lines = [System.IO.File]::ReadAllLines($envPath)
    $updated = Set-EnvFlag $lines "COURSE_EXAM_B2C_SALES_ENABLED"
    $updated = Set-EnvFlag $updated "BOOKLET_COURSE_SALES_ENABLED"
    $changed = ($lines.Count -ne $updated.Count)
    if (-not $changed) {
        for ($i = 0; $i -lt $lines.Count; $i++) {
            if ($lines[$i] -cne $updated[$i]) { $changed = $true; break }
        }
    }
    if ($changed) {
        $utf8 = New-Object System.Text.UTF8Encoding $false
        [System.IO.File]::WriteAllLines($envPath, $updated, $utf8)
        Write-DeployLog "FLAGS_WRITTEN=COURSE_EXAM_B2C_SALES_ENABLED,BOOKLET_COURSE_SALES_ENABLED"
    } else {
        Write-DeployLog "FLAGS_UNCHANGED=ok"
    }
    return $changed
}

function Invoke-DockerQuiet {
    param([string[]]$ArgumentList)
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $out = & $Docker @ArgumentList 2>&1
        return [pscustomobject]@{ ExitCode = $LASTEXITCODE; Output = ($out | Out-String).Trim() }
    } finally {
        $ErrorActionPreference = $prev
    }
}

function Reload-NginxService {
    param([string]$Service)
    $ids = @((& $Docker @ComposeArgs ps -q $Service) | ForEach-Object { $_.Trim() } | Where-Object { $_ })
    if ($ids.Count -eq 0) {
        Invoke-Checked $Docker ($ComposeArgs + @("up", "-d", "--no-deps", $Service))
        Write-DeployLog "NGINX_STARTED=$Service"
        return
    }
    foreach ($cid in $ids) {
        $chk = Invoke-DockerQuiet @("exec", $cid, "nginx", "-t")
        if ($chk.ExitCode -ne 0) { throw "$Service nginx -t failed: $($chk.Output)" }
        Invoke-Checked $Docker @("exec", $cid, "nginx", "-s", "reload")
    }
    Write-DeployLog "NGINX_RELOADED=$Service"
}

function Invoke-RollingSwap {
    param(
        [string]$Service,
        [string]$ReadyShellCmd,
        [int]$ReadyTimeoutSec = 180,
        [int]$DrainSec = 15,
        [bool]$ForceSwap = $false
    )
    $oldIds = @((& $Docker @ComposeArgs ps -q $Service) | ForEach-Object { $_.Trim() } | Where-Object { $_ })
    if ($oldIds.Count -eq 0) {
        Invoke-Checked $Docker ($ComposeArgs + @("up", "-d", "--no-deps", $Service))
        Write-DeployLog "ROLLING_COLD_START=$Service"
        return $true
    }

    $needsSwap = $ForceSwap -or ($oldIds.Count -ne 1)
    if (-not $needsSwap) {
        $oldId = $oldIds[0]
        $oldImageId = (Invoke-DockerQuiet @("inspect", "--format", "{{.Image}}", $oldId)).Output
        $imageTag = (Invoke-DockerQuiet @("inspect", "--format", "{{.Config.Image}}", $oldId)).Output
        $targetImageId = ""
        if ($imageTag) {
            $imgRes = Invoke-DockerQuiet @("image", "inspect", "--format", "{{.Id}}", $imageTag)
            if ($imgRes.ExitCode -eq 0) { $targetImageId = $imgRes.Output }
        }
        if (-not $targetImageId -or $oldImageId -ne $targetImageId) {
            $needsSwap = $true
        }
    }

    if (-not $needsSwap) {
        Write-DeployLog "ROLLING_SKIP=$Service (image unchanged)"
        return $false
    }

    $targetScale = $oldIds.Count + 1
    Write-DeployLog "ROLLING_START=$Service old=$($oldIds.Count) scale=$targetScale"
    Invoke-Checked $Docker ($ComposeArgs + @("up", "-d", "--no-deps", "--scale", "${Service}=${targetScale}", "--no-recreate", $Service))

    $allIds = @((& $Docker @ComposeArgs ps -q $Service) | ForEach-Object { $_.Trim() } | Where-Object { $_ })
    $newIds = @($allIds | Where-Object { $oldIds -notcontains $_ })
    if ($newIds.Count -eq 0) {
        throw "Rolling swap ucun yeni $Service konteyneri yaranmadi"
    }
    $newId = $newIds[0]

    $ready = $false
    $deadline = (Get-Date).AddSeconds($ReadyTimeoutSec)
    while ((Get-Date) -lt $deadline) {
        $runRes = Invoke-DockerQuiet @("inspect", "--format", "{{.State.Running}}", $newId)
        if ($runRes.Output -ne "true") {
            break
        }
        $probe = Invoke-DockerQuiet @("exec", $newId, "sh", "-c", $ReadyShellCmd)
        if ($probe.ExitCode -eq 0) {
            $ready = $true
            break
        }
        Start-Sleep -Seconds 2
    }

    if (-not $ready) {
        Write-DeployLog "ROLLING_ROLLBACK=$Service new=$newId failed readiness; keeping old live"
        Invoke-DockerQuiet @("stop", "-t", "5", $newId) | Out-Null
        Invoke-DockerQuiet @("rm", "-f", $newId) | Out-Null
        throw "Yeni $Service konteyneri hazir olmadi (kohne canli saxlanildi)"
    }

    # Gateway/tunnel-bridge nginx DNS (valid=1s) yeni konteyner IP-ni gotursun.
    Start-Sleep -Seconds 3

    foreach ($oid in $oldIds) {
        Write-DeployLog "ROLLING_DRAIN=$Service old=$oid"
        Invoke-DockerQuiet @("stop", "-t", "$DrainSec", $oid) | Out-Null
        Invoke-DockerQuiet @("rm", "-f", $oid) | Out-Null
    }

    Start-Sleep -Seconds 2
    Write-DeployLog "ROLLING_DONE=$Service active=$newId"
    return $true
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

    Invoke-LiveBackup

    Invoke-Checked $Git @("fetch", "origin", "master")
    Invoke-Checked $Git @("pull", "--ff-only", "origin", "master")
    $head = (& $Git rev-parse --short HEAD).Trim()
    Write-DeployLog "git ready $head"

    $flagsChanged = Ensure-LiveSalesFlags

    # 1. Evvel yalniz build et — kohne konteynerler fasile olmadan isleyir.
    Invoke-Checked $Docker ($ComposeArgs + @("build", "backend", "frontend", "omr-service", "worker", "celery-beat"))
    Write-DeployLog "compose build done"

    # 2. Altyapi + nginx reload (gateway ve tunnel-bridge kesilmeden konfiqi yenileyir).
    Invoke-Checked $Docker ($ComposeArgs + @("up", "-d", "--no-deps", "--no-recreate", "postgres", "redis", "minio", "cloudflared"))
    Reload-NginxService -Service "gateway"
    Reload-NginxService -Service "tunnel-bridge"

    # 3. OMR ve arxa fon servisleri (yalniz deyisibse yenilenir).
    Invoke-Checked $Docker ($ComposeArgs + @("up", "-d", "--no-deps", "omr-service"))

    # 4. Sifir-fasileli rolling swap: backend, sonra frontend.
    $backendSwapped = Invoke-RollingSwap -Service "backend" -ReadyShellCmd "curl -sf http://127.0.0.1:8000/health >/dev/null" -ReadyTimeoutSec 180 -DrainSec 20 -ForceSwap $flagsChanged
    $frontendSwapped = Invoke-RollingSwap -Service "frontend" -ReadyShellCmd "wget -qO- http://127.0.0.1:80/ >/dev/null 2>&1 || curl -sf http://127.0.0.1:80/ >/dev/null 2>&1" -ReadyTimeoutSec 60 -DrainSec 10 -ForceSwap $false

    if ($flagsChanged) {
        Invoke-Checked $Docker ($ComposeArgs + @("up", "-d", "--force-recreate", "--no-deps", "worker", "celery-beat"))
    } else {
        Invoke-Checked $Docker ($ComposeArgs + @("up", "-d", "--no-deps", "worker", "celery-beat"))
    }
    Write-DeployLog "rolling deploy done backend_swapped=$backendSwapped frontend_swapped=$frontendSwapped"

    $healthy = $false
    for ($i = 1; $i -le 36; $i++) {
        try {
            $local = Invoke-WebRequest -Uri "http://127.0.0.1:3003/health" -UseBasicParsing -TimeoutSec 10
            if ($local.StatusCode -eq 200) {
                $healthy = $true
                break
            }
        } catch {
            Start-Sleep -Seconds 2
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

    $alembicAfter = & $Docker @ComposeArgs exec -T backend alembic current
    Write-DeployLog "ALEMBIC_AFTER=$alembicAfter"
    if ("$alembicAfter" -match "20261219_0057") {
        $pub = Invoke-RestMethod -Uri "https://bilik.sayt.cam/api/settings/public" -TimeoutSec 30
        Write-DeployLog "PUBLIC_B2C=$($pub.course_exam_b2c_sales_enabled) PUBLIC_BOOKLET=$($pub.booklet_course_sales_enabled)"
        if (-not $pub.course_exam_b2c_sales_enabled) { throw "B2C flag public settings-de aktiv deyil" }
        if (-not $pub.booklet_course_sales_enabled) { throw "booklet flag public settings-de aktiv deyil" }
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
