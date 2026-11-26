$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
docker compose --profile benchmark run --rm benchmark
if ($LASTEXITCODE -ne 0) { throw 'La comparacion de rendimiento fallo; consulte el error de Docker.' }
Write-Host 'Resultado guardado en evidence/benchmark_latest.json' -ForegroundColor Green
