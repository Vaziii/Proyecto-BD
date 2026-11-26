$ErrorActionPreference = 'Continue'
$PSNativeCommandUseErrorActionPreference = $false
Set-Location (Split-Path -Parent $PSScriptRoot)
$evidence = Join-Path (Get-Location) 'evidence\worker-failure.txt'
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $evidence) | Out-Null
"Prueba de disponibilidad con replica $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')" | Set-Content -Encoding utf8 $evidence

function Invoke-Db([string]$Sql) {
  "`nPSQL> $Sql" | Add-Content -Encoding utf8 $evidence
  $output = & docker compose exec -T coordinator psql -X -U postgres -d ventas -P pager=off -c $Sql 2>&1
  $code = $LASTEXITCODE
  $output | Add-Content -Encoding utf8 $evidence
  if ($code -ne 0) { throw "La consulta PostgreSQL fallo con codigo $code." }
}

$worker = 'worker-ecuador'
$stopped = $false
try {
  Invoke-Db "SELECT min(n) AS min_active_placements FROM (SELECT count(*) FILTER (WHERE p.shardstate=1 AND n.isactive) AS n FROM pg_dist_shard s LEFT JOIN pg_dist_placement p USING (shardid) LEFT JOIN pg_dist_node n USING (groupid) WHERE s.logicalrelid='sales'::regclass GROUP BY s.shardid) q;"
  Invoke-Db "SELECT count(DISTINCT shardid) AS sales_shards FROM pg_dist_shard WHERE logicalrelid='sales'::regclass;"
  "`nDocker stop $worker (sin modificar metadatos Citus)" | Add-Content -Encoding utf8 $evidence
  & docker compose stop $worker 2>&1 | Add-Content -Encoding utf8 $evidence
  if ($LASTEXITCODE -ne 0) { throw 'No se pudo detener el worker de prueba.' }
  $stopped = $true

  Invoke-Db "SELECT count(*) AS sales_during_worker_failure FROM sales;"
  Invoke-Db "SELECT count(*) AS distributed_join_rows FROM sales s JOIN sale_items i ON i.customer_id=s.customer_id AND i.sale_id=s.sale_id;"

  "`nDocker start $worker" | Add-Content -Encoding utf8 $evidence
  & docker compose start $worker 2>&1 | Add-Content -Encoding utf8 $evidence
  if ($LASTEXITCODE -ne 0) { throw 'No se pudo reiniciar el worker.' }
  $ready = $false
  for ($attempt = 0; $attempt -lt 40; $attempt++) {
    & docker compose exec -T $worker pg_isready -U postgres -d ventas *> $null
    if ($LASTEXITCODE -eq 0) { $ready = $true; break }
    Start-Sleep -Seconds 2
  }
  if (-not $ready) { throw 'El worker no recupero su estado saludable.' }
  $stopped = $false
  Invoke-Db "SELECT nodename, isactive FROM pg_dist_node WHERE nodeid > 0 ORDER BY nodename;"
  Invoke-Db "SELECT count(*) AS sales_after_recovery FROM sales;"
} catch {
  "`nERROR: $($_.Exception.Message)" | Add-Content -Encoding utf8 $evidence
  throw
} finally {
  if ($stopped) {
    & docker compose start $worker *> $null
    for ($attempt = 0; $attempt -lt 40; $attempt++) {
      & docker compose exec -T $worker pg_isready -U postgres -d ventas *> $null
      if ($LASTEXITCODE -eq 0) { break }
      Start-Sleep -Seconds 2
    }
  }
  Get-Content $evidence
}
