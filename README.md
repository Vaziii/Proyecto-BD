# Ventas distribuidas con PostgreSQL y Citus

Proyecto académico de Bases de Datos Distribuidas. El entorno levanta un coordinador, cinco workers, pgAdmin y una API web con Docker Compose. El conjunto de prueba contiene 50 000 clientes, 500 000 ventas y 1 000 000 de líneas de detalle sintéticas.

## Arquitectura

- **Coordinador:** PostgreSQL con Citus 14.2; administra metadatos, enruta consultas y expone la base `ventas`.
- **Workers:** Ecuador, Colombia, Perú, Chile y Argentina; cada uno pertenece a su LAN regional y a una red interna compartida (`cluster_backplane`) para el tráfico entre workers. El coordinador participa en las seis redes.
- **Replicación:** 32 shards y factor 2 para las tablas distribuidas. Cada shard conserva dos placements en workers distintos.
- **Tablas de referencia:** `stores` y `products`, replicadas a los workers para simplificar las consultas de catálogo.
- **Datos distribuidos:** `customers`, `sales` y `sale_items` se particionan por `customer_id`. Ventas y detalle se colocan junto con el mismo cliente, lo que permite ejecutar su join localmente en el worker.
- **Aplicación:** API REST con FastAPI y una página web; pgAdmin está preconfigurado para conectarse al coordinador.

La clave de distribución `customer_id` se eligió porque las consultas frecuentes filtran por cliente y porque la clave se conserva entre ventas y su detalle. La base aplica claves primarias compatibles con Citus; con factor de replicación mayor que uno, Citus 14 no admite claves foráneas sobre estas tablas distribuidas. Por ello, la API comprueba que existan el cliente y los productos antes de registrar una operación. El generador de datos usa claves válidas.

## Requisitos

- Docker Desktop con Docker Compose v2.
- Git.
- Puertos locales libres: `8000`, `5050` y `55433`.
- Subredes Docker disponibles: `172.30.10.0/24` a `172.30.60.0/24`.

## Descargar y ejecutar

```powershell
git clone https://github.com/Vaziii/Proyecto-BD.git
cd Proyecto-BD
Copy-Item .env.example .env
notepad .env  # Configure dos claves locales únicas
docker compose up -d --build
```

El archivo `.env.example` solo define los nombres de variables; introduzca claves locales distintas antes de iniciar el stack. El archivo `.env` está excluido por Git. No comparta ese archivo ni reutilice contraseñas personales.

El servicio `setup` habilita Citus, registra los workers y crea el esquema. Cuando finalice, cargar los datos:

```powershell
docker compose --profile seed run --rm seed
```

Atajo para levantar el entorno y cargar la base:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/run-project.ps1
```

La carga es repetible: verifica conteos y evita volver a crear los registros existentes. Para borrar solo los volúmenes de este proyecto y comenzar de cero, use `docker compose down -v` y repita el inicio y la carga.

## Servicios

| Servicio | Dirección local | Acceso de laboratorio |
| --- | --- | --- |
| Interfaz web | http://localhost:8000 | Vista general, filtro por fechas, registro de venta y rendimiento |
| API interactiva | http://localhost:8000/docs | Endpoints FastAPI |
| pgAdmin | http://localhost:5050 | `admin@example.com` / valor local de `PGADMIN_PASSWORD` |
| PostgreSQL coordinador | `localhost:55433` | `postgres` / valor local de `POSTGRES_PASSWORD`, base `ventas` |

Los puertos se enlazan a `127.0.0.1`; los workers no publican sus puertos al host.

## Consultas y operaciones

La interfaz y la API permiten consultar ventas por rango de fechas, revisar agregados mensuales, ver productos por ingreso y registrar ventas. El endpoint de lectura acepta `customer_id`, `store_id`, `start_date`, `end_date` y `limit`. Una venta nueva usa `POST /api/sales` con un cliente y una lista de productos/cantidades.

```powershell
Invoke-RestMethod "http://localhost:8000/api/sales?start_date=2024-01-01&end_date=2024-02-01&limit=5"
Invoke-RestMethod http://localhost:8000/api/analytics/monthly
```

La interfaz documenta y ejecuta los flujos principales. La documentación OpenAPI está en `/docs`. La red compartida de backend permite el intercambio de resultados intermedios en joins entre tablas que no comparten colocación.

### Reporte distribuido por cliente

El panel incluye el acceso **Reporte por cliente** (`/reporte-clientes`). La
página ejecuta un `JOIN` entre `customers`, `sales` y `sale_items`, agrupa por
cliente y muestra las tareas, workers y colocación observados por Citus. El
endpoint equivalente es `GET /api/analytics/customer-sales?limit=10`.

El SQL reproducible está en `db/05_reporte_ventas_por_cliente.sql`; los
resultados de esta ejecución están en `evidence/salidas/` y las capturas
ordenadas del paso a paso en `evidence/capturas/10_...` a `12_...`. La
diapositiva individual para insertar en el deck está en
`docs/Diapositiva_Consulta_Distribuida_B1_Final.pptx`, y el guion de exposición
en `docs/Guion_Consulta_Distribuida_B1.md`. El deck de diez láminas se conserva
intacto.

## Verificación de distribución y pruebas

```powershell
docker compose exec coordinator psql -U postgres -d ventas -f /scripts/03_verify_distribution.sql
powershell -ExecutionPolicy Bypass -File scripts/run-benchmark.ps1
powershell -ExecutionPolicy Bypass -File scripts/simulate-worker-failure.ps1
```

El benchmark compara la agregación mensual en una copia local y en tablas distribuidas, y un join con shards colocados y sin colocación. Registra tiempos medianos, repeticiones y validación de equivalencia en `evidence/benchmark_latest.json`. Son mediciones del equipo local; pueden variar según CPU, memoria, disco y carga.

`scripts/simulate-worker-failure.ps1` detiene y vuelve a iniciar `worker-ecuador` con Docker Compose, sin cambiar metadatos de Citus. Durante la interrupción consulta ventas y hace un join usando los placements restantes; al final confirma que los cinco nodos están activos. El registro se guarda en `evidence/worker-failure.txt`. Esto prueba continuidad de lecturas con réplica 2 durante la caída de un worker; no equivale a un mecanismo automático de detección de fallos.

Consultas SQL de ejemplo y verificación están en `db/03_verify_distribution.sql` y `db/04_queries.sql`. El diagrama lógico del modelo y los resultados usados en el informe están en `evidence/`.

## Estructura

- `docker-compose.yml`: coordinador, cinco workers, LAN virtuales, pgAdmin, API y tareas de carga/benchmark.
- `db/01_schema.sql`: modelo relacional, tablas de referencia, tablas distribuidas y copias locales para comparación.
- `db/servers.json`: conexión precargada para pgAdmin.
- `api/app/main.py`: endpoints, consultas y registro de ventas.
- `api/app/seed.py`: conjunto de datos reproducible.
- `api/app/benchmark.py`: comparación de consultas.
- `api/app/static/index.html`: panel web.
- `scripts/`: inicio, benchmark y simulación de worker.
- `evidence/capturas/`: capturas del proceso ejecutado.
- `evidence/`: resultados de distribución, benchmark y disponibilidad.
- `docs/`: informe final en DOCX/PDF y diapositivas para la presentación.
