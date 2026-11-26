$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)

docker compose up -d --build
if ($LASTEXITCODE -ne 0) { throw 'No se pudo iniciar el cluster. Revise Docker Desktop y vuelva a intentar.' }

$setupStatus = docker compose ps --all --status exited --format json | ConvertFrom-Json | Where-Object { $_.Service -eq 'setup' }
if ($setupStatus -and $setupStatus.ExitCode -ne 0) {
  docker compose logs setup
  throw 'La preparacion del esquema fallo. Revise el registro anterior.'
}

docker compose --profile seed run --rm seed
if ($LASTEXITCODE -ne 0) { throw 'La carga de datos fallo. Consulte docker compose logs.' }

Write-Host ''
Write-Host 'Proyecto listo:' -ForegroundColor Green
Write-Host '  Panel:       http://localhost:8000'
Write-Host '  API:         http://localhost:8000/docs'
Write-Host '  pgAdmin:     http://localhost:5050'
Write-Host '  PostgreSQL:  localhost:55433 (base ventas, usuario postgres)'
Write-Host '  pgAdmin:     admin@example.com'
Write-Host '  Clave local: valor de PGADMIN_PASSWORD en .env'
