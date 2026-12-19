# Yalniz frontend: ehtiyat, Dockerfile.prod build, backend ve migrasiya toxunulmur.
$ErrorActionPreference = "Stop"

$RepoRoot = "C:\laragon\www\imtahansistemi"
$LogDir = Join-Path $RepoRoot "logs"
$LogFile = Join-Path $LogDir "live-frontend-deploy.log"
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
    param([string]$FilePath, [string[]]$ArgumentList)
    & $FilePath @ArgumentList
    if ($LASTEXITCODE -ne 0) {
        throw "$FilePath $($ArgumentList -join ' ') failed with exit $LASTEXITCODE"
    }
}

New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
Set-Location $RepoRoot

$head = (& $Git rev-parse HEAD).Trim()
Write-DeployLog "frontend deploy start head=$head host=$env:COMPUTERNAME"
if ($head -notmatch "^[0-9a-f]{40}$") { throw "HEAD oxunmadi" }

$dirty = & $Git status --porcelain --untracked-files=no
if ($dirty) { throw "Canli repoda tracked deyisiklik var:`n$dirty" }

$backendBefore = (& $Docker @ComposeArgs ps -q backend).Trim()
$frontendBefore = (& $Docker @ComposeArgs ps -q frontend).Trim()
$pgId = (& $Docker @ComposeArgs ps -q postgres).Trim()
$minioId = (& $Docker @ComposeArgs ps -q minio).Trim()
if (-not $backendBefore) { throw "backend konteyneri islemir" }
if (-not $frontendBefore) { throw "frontend konteyneri islemir" }
if (-not $pgId) { throw "postgres konteyneri islemir" }
if (-not $minioId) { throw "minio konteyneri islemir" }
Write-DeployLog "BACKEND_BEFORE=$backendBefore"
Write-DeployLog "FRONTEND_BEFORE=$frontendBefore"

$alembic = & $Docker @ComposeArgs exec -T backend alembic current
Write-DeployLog "ALEMBIC_BEFORE=$alembic"

$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$backupRoot = Join-Path $RepoRoot "backups\predeploy-$stamp"
New-Item -ItemType Directory -Force -Path $backupRoot | Out-Null

Invoke-Checked $Docker @("exec", $pgId, "sh", "-c", 'pg_dump -Fc -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f /tmp/predeploy-frontend.dump')
$dumpPath = Join-Path $backupRoot "postgres.dump"
Invoke-Checked $Docker @("cp", "${pgId}:/tmp/predeploy-frontend.dump", $dumpPath)
$dumpSize = (Get-Item $dumpPath).Length
Write-DeployLog "PG_DUMP_BYTES=$dumpSize"
if ($dumpSize -lt 10240) { throw "postgres backup cox kicikdir: $dumpSize" }

$countSql = Join-Path $backupRoot "restore-count.sql"
"SELECT count(*)::text FROM pg_catalog.pg_tables WHERE schemaname = 'public';" |
    Set-Content -Path $countSql -Encoding ASCII
Invoke-Checked $Docker @("cp", $countSql, "${pgId}:/tmp/restore-count.sql")

Invoke-Checked $Docker @("cp", $dumpPath, "${pgId}:/tmp/predeploy-frontend.dump")
$dumpList = & $Docker exec $pgId pg_restore --list /tmp/predeploy-frontend.dump
if ($LASTEXITCODE -ne 0) { throw "yeni backup pg_restore --list failed" }
$dumpTables = @($dumpList | Where-Object { $_ -match " TABLE public " }).Count
Write-DeployLog "DUMP_PUBLIC_TABLES=$dumpTables"
if ($dumpTables -lt 1) { throw "yeni backup icinde public table yoxdur" }

Invoke-Checked $Docker @("exec", $pgId, "sh", "-c", 'dropdb -U "$POSTGRES_USER" --if-exists imtahan_restore_verify && createdb -U "$POSTGRES_USER" imtahan_restore_verify')
& $Docker exec $pgId sh -c 'pg_restore -U "$POSTGRES_USER" -d imtahan_restore_verify --no-owner /tmp/predeploy-frontend.dump'
$restoreExit = $LASTEXITCODE
Write-DeployLog "PG_RESTORE_EXIT=$restoreExit"
$restoreTables = (& $Docker exec $pgId sh -c 'psql -U "$POSTGRES_USER" -d imtahan_restore_verify -tA -f /tmp/restore-count.sql' | Out-String).Trim()
Write-DeployLog "RESTORE_PUBLIC_TABLES=$restoreTables"
if ([string]::IsNullOrWhiteSpace($restoreTables)) { throw "restore table count null oldu" }
if ([int]$restoreTables -ne [int]$dumpTables) {
    throw "snapshot table sayi uygun gelmedi dump=$dumpTables restore=$restoreTables"
}
if ($restoreExit -gt 1) { throw "pg_restore failed with exit $restoreExit" }
Invoke-Checked $Docker @("exec", $pgId, "sh", "-c", 'dropdb -U "$POSTGRES_USER" --if-exists imtahan_restore_verify')
Write-DeployLog "RESTORE_TEST=ok"

$minioDir = Join-Path $backupRoot "minio"
New-Item -ItemType Directory -Force -Path $minioDir | Out-Null
Invoke-Checked $Docker @("cp", "${minioId}:/data/.", $minioDir)
if (-not (Test-Path (Join-Path $RepoRoot ".env"))) { throw ".env tapilmadi" }
Copy-Item (Join-Path $RepoRoot ".env") (Join-Path $backupRoot "env.copy")
Write-DeployLog "BACKUP_DIR=$backupRoot"
Write-DeployLog "PREDEPLOY_BACKUP_OK"

Invoke-Checked $Docker ($ComposeArgs + @("build", "frontend"))
Invoke-Checked $Docker ($ComposeArgs + @("up", "-d", "--no-deps", "--force-recreate", "frontend"))

$backendAfter = (& $Docker @ComposeArgs ps -q backend).Trim()
$frontendAfter = (& $Docker @ComposeArgs ps -q frontend).Trim()
Write-DeployLog "BACKEND_AFTER=$backendAfter"
Write-DeployLog "FRONTEND_AFTER=$frontendAfter"
if ($backendAfter -ne $backendBefore) { throw "backend konteyneri deyisdi: $backendBefore -> $backendAfter" }
if (-not $frontendAfter) { throw "frontend konteyneri qalxmadi" }
if ($frontendAfter -eq $frontendBefore) { throw "frontend konteyneri yeniden yaradilmadi" }

$healthy = $false
for ($i = 1; $i -le 24; $i++) {
    try {
        $local = Invoke-WebRequest -Uri "http://127.0.0.1:3003/health" -UseBasicParsing -TimeoutSec 10
        if ($local.StatusCode -eq 200) { $healthy = $true; break }
    } catch {
        Start-Sleep -Seconds 5
    }
}
if (-not $healthy) { throw "Lokal health ugursuz" }

$page = Invoke-WebRequest -Uri "http://127.0.0.1:3003/" -UseBasicParsing -TimeoutSec 20
if ($page.Content -notmatch 'src="(/assets/index-[^"]+\.js)"') { throw "frontend asset tapilmadi" }
Write-DeployLog "FRONTEND_ASSET=$($Matches[1])"

$public = Invoke-WebRequest -Uri "https://bilik.sayt.cam/health" -UseBasicParsing -TimeoutSec 20
if ($public.StatusCode -ne 200) { throw "public health ugursuz" }

$alembicAfter = & $Docker @ComposeArgs exec -T backend alembic current
Write-DeployLog "ALEMBIC_AFTER=$alembicAfter"
Write-DeployLog "frontend deploy ok $head"
Write-Output "LIVE_FRONTEND_DEPLOY_OK $head"
