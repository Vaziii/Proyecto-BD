# Ventas internacionales distribuidas con Citus

Proyecto académico para Base de Datos Distribuida (GR1SW). Implementa PostgreSQL con Citus mediante Docker Compose, un coordinador, cinco workers, cinco redes LAN virtuales, una tabla de ventas distribuida por país y un generador reproducible de 10 000 registros sintéticos.

## Requisitos

- Docker Desktop con Docker Compose v2.
- Git para clonar el repositorio.
- Puertos locales disponibles: 55433 y subredes 172.30.10.0/24 a 172.30.50.0/24.

## Descargar el proyecto

```powershell
git clone https://github.com/Vaziii/Proyecto-BD.git
cd Proyecto-BD
```

Docker Compose descarga automáticamente la imagen `citusdata/citus:14.2.0`; no hace falta enviar ni construir una imagen propia. Los archivos SQL del repositorio crean el esquema y vuelven a generar los datos, por lo que cada integrante puede reconstruir su propia base local.

## Puesta en marcha

1. Opcional: copie `.env.example` como `.env` para establecer una contraseña local de desarrollo. No agregue `.env` al repositorio.
2. Inicie el coordinador y los cinco workers:

   ```powershell
   docker compose up -d
   docker compose ps --all
   ```

   El servicio `setup` activa Citus, crea la tabla `ventas` y registra los cinco workers. Espere hasta que los contenedores de PostgreSQL aparezcan saludables y `setup` termine.

3. Distribuya la tabla por la columna `pais`:

   ```powershell
   docker compose exec coordinator psql -U postgres -d ventas_internacionales -f /scripts/03_distribute.sql
   ```

4. Genere los 10 000 registros sintéticos y compruebe el conteo:

   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts/seed.ps1
   ```

5. Ejecute las tres consultas del examen:

   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts/run-queries.ps1
   ```

6. Para abrir una sesión SQL interactiva:

   ```powershell
   docker compose exec coordinator psql -U postgres -d ventas_internacionales
   ```

   Consultas útiles: `SELECT * FROM citus_get_active_worker_nodes();`, `SELECT * FROM pg_dist_node;` y `\d+ ventas`.

7. Para detener los contenedores y conservar los datos:

   ```powershell
   docker compose down
   ```

   Para reiniciar el ejercicio desde cero y borrar los volúmenes de este proyecto:

   ```powershell
   docker compose down -v
   docker compose up -d
   ```

   Después vuelva a ejecutar los pasos 3 y 4.

## Estructura

- `docker-compose.yml`: coordinador, cinco workers y cinco redes bridge `/24` independientes.
- `db/01_schema.sql`: extensión Citus y definición de `ventas`.
- `db/02_register_workers.sql`: registro de los cinco workers.
- `db/03_distribute.sql`: distribución hash por `pais`, con 32 shards.
- `db/04_seed.sql`: carga sintética reproducible de 10 000 ventas.
- `db/05_queries.sql`: ventas por país, top 5 de productos y filtro de Ecuador.
- `scripts/`: comandos PowerShell para iniciar, poblar y consultar.
- `evidence/capturas/`: 14 capturas del proceso ejecutado.
- `evidence/salidas/`: resultados detallados de Docker y PostgreSQL usados como evidencia.

## Modelo y datos

La tabla incluye UUID, país, fecha, cliente, producto, categoría, cantidad, precio unitario, total generado y moneda. La clave primaria compuesta `(id_venta, pais)` incluye la columna de distribución. Los valores monetarios se agrupan por país y moneda local; no representan una conversión cambiaria. Los datos de clientes y ventas son sintéticos.

Los rangos `172.30.10.0/24` a `172.30.50.0/24` deben estar disponibles en el equipo. El puerto del coordinador se publica únicamente en `127.0.0.1:55433`; los workers no exponen puertos al host.

## Nota sobre shards

La columna `pais` tiene cinco valores posibles. En la ejecución de evidencia, esos valores ocuparon tres IDs de shard; Colombia y Perú compartieron un shard hash. Los 32 shards tienen placements distribuidos entre los cinco workers, pero eso no garantiza un worker distinto para cada país.


## Alcance de la configuración de red

Esta configuración es para un laboratorio local: las conexiones internas de PostgreSQL confían en las redes privadas de Docker y el coordinador se publica solo en `127.0.0.1:55433`. No cambie ese enlace a `0.0.0.0` ni abra el puerto de PostgreSQL a Internet.
