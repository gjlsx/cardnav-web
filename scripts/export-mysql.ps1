[CmdletBinding(DefaultParameterSetName = 'Export')]
param(
  [Parameter(Mandatory = $true, ParameterSetName = 'Export')]
  [string]$OutputPath,
  [ValidateSet('public-runtime', 'local-backup')]
  [string]$Scope = 'public-runtime',
  [Parameter(Mandatory = $true, ParameterSetName = 'Preview')]
  [switch]$Preview
)

$ErrorActionPreference = 'Stop'
$mysqlBin = 'D:\phpStudy\MySQL\bin'
$dumpExe = Join-Path $mysqlBin 'mysqldump.exe'

$database = if ($env:MYSQL_DATABASE) { $env:MYSQL_DATABASE } else { 'ailovemoney' }
$hostName = if ($env:MYSQL_HOST) { $env:MYSQL_HOST } else { '127.0.0.1' }
$port = if ($env:MYSQL_PORT) { $env:MYSQL_PORT } else { '3306' }
$user = if ($env:MYSQL_USER) { $env:MYSQL_USER } else { 'root' }
if ($database -notmatch '^[A-Za-z0-9_]+$') { throw 'Invalid MYSQL_DATABASE identifier' }

# Only these merged public tables may leave the local collection/audit database.
$publicTables = @(
  'public_snapshot_entries', 'reference_data_sources', 'shop_sites', 'shop_products',
  'catalog_products', 'catalog_plan_models', 'shop_site_model_coverage',
  'gateway_sites', 'gateway_model_prices', 'gateway_model_coverage',
  'official_prices', 'model_leaderboards'
)
$tables = @()
$replaceTables = @()
$selection = @('--routines', '--events', '--databases', $database)
if ($Scope -eq 'public-runtime') {
  $tables = $publicTables
  # Stable entity keys preserve submissions; generated IDs need snapshot replacement.
  $replaceTables = @($publicTables | Where-Object { $_ -notin @('gateway_sites', 'shop_sites') })
  $selection = @('--skip-triggers', '--no-create-info', '--replace', '--complete-insert', '--skip-add-locks', '--skip-disable-keys', $database) + $tables
}
if ($Preview) {
  @{ scope = $Scope; tables = $tables; selection = $selection; replace_tables = $replaceTables } | ConvertTo-Json -Depth 3
  exit 0
}
if (-not (Test-Path -LiteralPath $dumpExe)) { throw "mysqldump.exe not found at $dumpExe" }
if (-not $env:MYSQL_PWD -and $env:MYSQL_PASSWORD) { $env:MYSQL_PWD = $env:MYSQL_PASSWORD }

& $dumpExe --host=$hostName --port=$port --user=$user --single-transaction --default-character-set=utf8mb4 --result-file=$OutputPath @selection
if ($LASTEXITCODE -ne 0) { throw "mysqldump failed with exit code $LASTEXITCODE" }
if ($Scope -eq 'public-runtime') {
  $utf8 = New-Object System.Text.UTF8Encoding($false)
  $dump = [System.IO.File]::ReadAllText($OutputPath, $utf8)
  $deletes = ($replaceTables | ForEach-Object { 'DELETE FROM `' + $_ + '`;' }) -join "`n"
  [System.IO.File]::WriteAllText($OutputPath, "START TRANSACTION;`n$deletes`n$dump`nCOMMIT;`n", $utf8)
}
Write-Output "Exported $Scope from $database to $OutputPath"
