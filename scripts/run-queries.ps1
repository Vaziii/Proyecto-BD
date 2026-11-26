$ErrorActionPreference = 'Stop'
docker compose exec -T coordinator psql -U postgres -d ventas_internacionales -P pager=off -f /scripts/05_queries.sql
