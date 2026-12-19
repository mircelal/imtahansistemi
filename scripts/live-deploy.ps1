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

    & $Docker exec $pgId pg_restore --list /tmp/predeploy.dump | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "pg_restore --list failed" }
    Write-DeployLog "PG_DUMP_LIST=ok"

    $countSql = Join-Path $backupRoot "restore-count.sql"
    "SELECT count(*)::text FROM pg_catalog.pg_tables WHERE schemaname = 'public';" |
        Set-Content -Path $countSql -Encoding ASCII
    Invoke-Checked $Docker @("cp", $countSql, "${pgId}:/tmp/restore-count.sql")
    $sourceTables = (& $Docker exec $pgId sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tA -f /tmp/restore-count.sql' | Out-String).Trim()
    if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($sourceTables)) {
        throw "source table count oxunmadi"
    }

    $existingDump = Get-ChildItem -Path (Join-Path $RepoRoot "backups") -Recurse -Filter "postgres.dump" -ErrorAction SilentlyContinue |
        Where-Object { $_.Length -eq 347784 } |
        Select-Object -First 1
    if (-not $existingDump) { throw "347784 baytliq movcud backup tapilmadi" }
    Write-DeployLog "PRESERVED_DUMP=$($existingDump.FullName) BYTES=$($existingDump.Length)"
    Invoke-Checked $Docker @("cp", $existingDump.FullName, "${pgId}:/tmp/existing-predeploy.dump")
    Invoke-Checked $Docker @("exec", $pgId, "sh", "-c", 'dropdb -U "$POSTGRES_USER" --if-exists imtahan_restore_verify && createdb -U "$POSTGRES_USER" imtahan_restore_verify')
    & $Docker exec $pgId sh -c 'pg_restore -U "$POSTGRES_USER" -d imtahan_restore_verify --no-owner /tmp/existing-predeploy.dump'
    $existingRestoreExit = $LASTEXITCODE
    Write-DeployLog "EXISTING_PG_RESTORE_EXIT=$existingRestoreExit"
    $existingTables = (& $Docker exec $pgId sh -c 'psql -U "$POSTGRES_USER" -d imtahan_restore_verify -tA -f /tmp/restore-count.sql' | Out-String).Trim()
    Write-DeployLog "EXISTING_RESTORE_PUBLIC_TABLES=$existingTables"
    if ([string]::IsNullOrWhiteSpace($existingTables)) { throw "movcud backup restore table count null oldu" }
    if ([int]$existingTables -lt 1) { throw "movcud backup restore test failed" }
    if ([int]$existingTables -ne [int]$sourceTables) {
        throw "movcud backup restore sayi uygun gelmedi source=$sourceTables restore=$existingTables"
    }
    if ($existingRestoreExit -gt 1) { throw "movcud backup pg_restore failed with exit $existingRestoreExit" }
    if (-not (Test-Path -LiteralPath $existingDump.FullName) -or (Get-Item -LiteralPath $existingDump.FullName).Length -ne 347784) {
        throw "movcud backup fayli qorunmadi"
    }
    Write-DeployLog "EXISTING_RESTORE_TEST=ok"

    Invoke-Checked $Docker @("exec", $pgId, "sh", "-c", 'dropdb -U "$POSTGRES_USER" --if-exists imtahan_restore_verify && createdb -U "$POSTGRES_USER" imtahan_restore_verify')
    & $Docker exec $pgId sh -c 'pg_restore -U "$POSTGRES_USER" -d imtahan_restore_verify --no-owner /tmp/predeploy.dump'
    $restoreExit = $LASTEXITCODE
    Write-DeployLog "PG_RESTORE_EXIT=$restoreExit"

    $restoreTables = (& $Docker exec $pgId sh -c 'psql -U "$POSTGRES_USER" -d imtahan_restore_verify -tA -f /tmp/restore-count.sql' | Out-String).Trim()
    Write-DeployLog "SOURCE_PUBLIC_TABLES=$sourceTables"
    Write-DeployLog "RESTORE_PUBLIC_TABLES=$restoreTables"
    if ([string]::IsNullOrWhiteSpace($restoreTables)) { throw "restore table count null oldu" }
    if ([int]$restoreTables -lt 1) { throw "restore test failed: public table yoxdur" }
    if ([int]$restoreTables -ne [int]$sourceTables) {
        throw "restore table sayi uygun gelmedi source=$sourceTables restore=$restoreTables"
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

function Enable-LiveSalesFlags {
    $envPath = Join-Path $RepoRoot ".env"
    if (-not (Test-Path $envPath)) { throw ".env tapilmadi" }
    $lines = [System.IO.File]::ReadAllLines($envPath)
    $lines = Set-EnvFlag $lines "COURSE_EXAM_B2C_SALES_ENABLED"
    $lines = Set-EnvFlag $lines "BOOKLET_COURSE_SALES_ENABLED"
    $utf8 = New-Object System.Text.UTF8Encoding $false
    [System.IO.File]::WriteAllLines($envPath, $lines, $utf8)
    Write-DeployLog "FLAGS_WRITTEN=COURSE_EXAM_B2C_SALES_ENABLED,BOOKLET_COURSE_SALES_ENABLED"

    Invoke-Checked $Docker ($ComposeArgs + @("up", "-d", "--force-recreate", "--no-deps", "backend"))
    Invoke-Checked $Docker ($ComposeArgs + @("up", "-d", "--force-recreate", "--no-deps", "worker", "celery-beat"))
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

    Invoke-Checked $Docker ($ComposeArgs + @("up", "--build", "-d"))
    Write-DeployLog "compose up --build -d done"

    $healthy = $false
    for ($i = 1; $i -le 36; $i++) {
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

    Enable-LiveSalesFlags

    $healthy = $false
    for ($i = 1; $i -le 36; $i++) {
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
        throw "Flag sonrasi lokal health ugursuz"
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
