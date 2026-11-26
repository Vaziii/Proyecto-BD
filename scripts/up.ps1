$ErrorActionPreference = 'Stop'
docker compose up -d
docker compose wait setup
docker compose ps --all
