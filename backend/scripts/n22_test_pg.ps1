# N2.2: portable PostgreSQL on 55432 — ASCII path (non-ASCII Windows user path-ları initdb-ni pozur).
# Canlı volume-a toxunmur. İstifadə: powershell -File backend/scripts/n22_test_pg.ps1 start|stop|status|env

param(
  [Parameter(Mandatory = $true)]
  [ValidateSet("start", "stop", "status", "env", "init")]
  [string]$Action
)

$ErrorActionPreference = "Stop"
$Root = "C:\imtahan_n22_pg"
$Bin = Join-Path $Root "pgsql\bin"
$Data = Join-Path $Root "data"
$Log = Join-Path $Root "n22.log"
$PassFile = Join-Path $Root "n22_test.pass"
$Port = 55432
$DbName = "imtahan_n22_test"
$DbUser = "n22_test"
$LegacySrc = Join-Path $env:LOCALAPPDATA "imtahan-n22-pgsql\pgsql"

function Get-Pass {
  if (Test-Path $PassFile) { return (Get-Content $PassFile -Raw).Trim() }
  $p = "n22_test_pass"
  Set-Content -Path $PassFile -Value $p -NoNewline
  return $p
}

function Assert-Bin {
  if (-not (Test-Path (Join-Path $Bin "postgres.exe"))) {
    if (Test-Path (Join-Path $LegacySrc "bin\postgres.exe")) {
      New-Item -ItemType Directory -Force -Path $Root | Out-Null
      Copy-Item -Recurse -Force $LegacySrc (Join-Path $Root "pgsql")
    }
  }
  if (-not (Test-Path (Join-Path $Bin "postgres.exe"))) {
    throw "pgsql\bin tapılmadı: $Bin"
  }
}

function Init-Cluster {
  Assert-Bin
  if (Test-Path (Join-Path $Data "PG_VERSION")) { return }
  New-Item -ItemType Directory -Force -Path $Data | Out-Null
  $pw = Get-Pass
  $pwFile = Join-Path $Root "init.pw"
  Set-Content -Path $pwFile -Value $pw -NoNewline
  & (Join-Path $Bin "initdb.exe") -D $Data -U postgres -A password --pwfile=$pwFile -E UTF8 --locale=C
  if ($LASTEXITCODE -ne 0) { throw "initdb failed: $LASTEXITCODE" }
  Remove-Item $pwFile -Force -ErrorAction SilentlyContinue
  $conf = Join-Path $Data "postgresql.conf"
  (Get-Content $conf) `
    -replace "^#?port\s*=.*", "port = $Port" `
    -replace "^#?listen_addresses\s*=.*", "listen_addresses = '127.0.0.1'" |
    Set-Content $conf
}

function Start-Pg {
  Assert-Bin
  Init-Cluster
  $running = Get-NetTCPConnection -LocalPort $Port -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($running) {
    Write-Output "already listening on $Port"
  } else {
    & (Join-Path $Bin "pg_ctl.exe") -D $Data -l $Log -o "-p $Port" start | Out-Host
    Start-Sleep -Seconds 2
  }
  $pw = Get-Pass
  $env:PGPASSWORD = $pw
  $psql = Join-Path $Bin "psql.exe"
  $exists = & $psql -h 127.0.0.1 -p $Port -U postgres -d postgres -tAc "SELECT 1 FROM pg_roles WHERE rolname='$DbUser'"
  if ($exists -ne "1") {
    & $psql -h 127.0.0.1 -p $Port -U postgres -d postgres -c "CREATE ROLE $DbUser LOGIN PASSWORD '$pw';" | Out-Host
  }
  $dbOk = & $psql -h 127.0.0.1 -p $Port -U postgres -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='$DbName'"
  if ($dbOk -ne "1") {
    & $psql -h 127.0.0.1 -p $Port -U postgres -d postgres -c "CREATE DATABASE $DbName OWNER $DbUser;" | Out-Host
  }
  Write-Output "ready $DbName on $Port"
}

function Stop-Pg {
  Assert-Bin
  if (Test-Path (Join-Path $Data "postmaster.pid")) {
    & (Join-Path $Bin "pg_ctl.exe") -D $Data stop -m fast | Out-Host
  } else {
    Write-Output "not running"
  }
}

switch ($Action) {
  "init" { Init-Cluster }
  "start" { Start-Pg }
  "stop" { Stop-Pg }
  "status" {
    $c = Get-NetTCPConnection -LocalPort $Port -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($c) { "listening pid=$($c.OwningProcess)" } else { "port $Port closed" }
  }
  "env" {
    $pw = Get-Pass
    Write-Output "TEST_DATABASE_URL=postgresql+asyncpg://${DbUser}:${pw}@127.0.0.1:${Port}/${DbName}"
    Write-Output "TEST_SYNC_DATABASE_URL=postgresql://${DbUser}:${pw}@127.0.0.1:${Port}/${DbName}"
  }
}
