$ErrorActionPreference = 'Stop'
docker compose exec -T coordinator psql -U postgres -d ventas_internacionales -v ON_ERROR_STOP=1 -f /scripts/04_seed.sql
docker compose exec -T coordinator psql -U postgres -d ventas_internacionales -P pager=off -c "SELECT COUNT(*) AS registros FROM ventas;"
