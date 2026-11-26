from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence"
LOGS = EVIDENCE / "salidas"
DB = "ventas_internacionales"
WORKERS = [
    "worker-ecuador",
    "worker-colombia",
    "worker-peru",
    "worker-chile",
    "worker-argentina",
]


def run(tag: str, args: list[str], *, check: bool = True) -> str:
    result = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    output = (result.stdout + result.stderr).strip()
    (LOGS / f"{tag}.txt").write_text(output + "\n", encoding="utf-8")
    if check and result.returncode:
        raise RuntimeError(f"Command failed ({result.returncode}): {' '.join(args)}\n{output}")
    return output


def psql(tag: str, sql: str) -> str:
    return run(tag, ["docker", "compose", "exec", "-T", "coordinator", "psql", "-X", "-U", "postgres", "-d", DB, "-P", "pager=off", "-P", "border=2", "-c", sql])


def main() -> None:
    parser = argparse.ArgumentParser(description="Run and record the project steps and SQL evidence.")
    parser.add_argument("--reset", action="store_true", help="Remove only this Compose project's generated volumes before recreating the database.")
    args = parser.parse_args()
    LOGS.mkdir(parents=True, exist_ok=True)
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    steps: dict[str, dict[str, str]] = {}

    if args.reset:
        run("00_reset", ["docker", "compose", "down", "-v"])

    up = run("03_compose_up", ["docker", "compose", "up", "-d"])
    steps["compose_up"] = {
        "title": "Ejecución de Docker Compose",
        "detail": "Se inicia el coordinador, los cinco workers y la preparación inicial del esquema.",
        "command": "docker compose up -d",
        "output": up,
    }
    wait = run("setup_wait", ["docker", "compose", "wait", "setup"])
    steps["setup_wait"] = {
        "title": "Preparación del clúster",
        "detail": "El servicio de configuración habilita Citus, crea la tabla y registra los cinco workers.",
        "command": "docker compose wait setup",
        "output": wait + "\n\n" + run("setup_logs", ["docker", "compose", "logs", "--no-color", "setup"]),
    }

    networks = []
    network_lines = []
    for country in ["ecuador", "colombia", "peru", "chile", "argentina"]:
        name = f"ventas-internacionales-citus_lan_{country}"
        raw = run(f"network_{country}", ["docker", "network", "inspect", name, "--format", "{{json .IPAM.Config}}"])
        networks.append({"name": name, "ipam": json.loads(raw)})
        subnet = json.loads(raw)[0]["Subnet"]
        network_lines.append(f"{name:<48} bridge   {subnet}")
    network_ls = run("02_network_list", ["docker", "network", "ls", "--filter", "name=ventas-internacionales-citus", "--format", "{{.Name}}\t{{.Driver}}"])
    steps["networks"] = {
        "title": "Cinco LAN virtuales independientes",
        "detail": "Docker Compose crea cinco bridges con subredes distintas; cada worker usa su LAN y el coordinador participa en las cinco.",
        "command": "docker network ls  +  docker network inspect <red>",
        "output": "REDES DEL PROYECTO\n" + "\n".join(network_lines) + "\n\nSALIDA docker network ls\n" + network_ls,
    }

    ps = run("04_docker_ps", ["docker", "ps", "--filter", "name=ventas-internacionales-citus", "--format", "table {{.Names}}\t{{.Image}}\t{{.Status}}"])
    steps["docker_ps"] = {
        "title": "Estado de los contenedores",
        "detail": "Se comprueba que los seis nodos de base de datos estén activos y que la preparación inicial haya terminado.",
        "command": "docker ps --filter name=ventas-internacionales-citus",
        "output": ps,
    }

    connectivity_args = [
        "docker", "compose", "exec", "-T", "coordinator", "/bin/bash", "-lc",
        "for host in worker-ecuador worker-colombia worker-peru worker-chile worker-argentina; do printf '%-22s ' \"$host\"; pg_isready -h \"$host\" -p 5432 -U postgres -d ventas_internacionales; done",
    ]
    connectivity = run("05_conectividad", connectivity_args)
    steps["connectivity"] = {
        "title": "Conectividad entre nodos",
        "detail": "Desde el coordinador se prueba la conexión PostgreSQL a cada worker por su nombre de servicio y su LAN.",
        "command": "pg_isready -h <worker> -p 5432 -U postgres -d ventas_internacionales",
        "output": connectivity,
    }

    extension = psql("06_extension", "SELECT extname, extversion FROM pg_extension WHERE extname = 'citus';")
    active = psql("06_workers_activos", "SELECT * FROM citus_get_active_worker_nodes() ORDER BY node_name;")
    nodes = psql("06_pg_dist_node", "SELECT nodeid, groupid, nodename, nodeport, isactive, noderole FROM pg_dist_node ORDER BY nodeid;")
    steps["citus"] = {
        "title": "Extensión Citus y registro de workers",
        "detail": "Se valida la extensión, los cinco workers activos y el catálogo pg_dist_node del coordinador.",
        "command": "SELECT * FROM citus_get_active_worker_nodes();\nSELECT * FROM pg_dist_node;",
        "output": "EXTENSIÓN\n" + extension + "\n\nWORKERS ACTIVOS\n" + active + "\n\npg_dist_node\n" + nodes,
    }

    schema = run("07_estructura_tabla", ["docker", "compose", "exec", "-T", "coordinator", "psql", "-X", "-U", "postgres", "-d", DB, "-P", "pager=off", "-c", "\\d ventas"])
    steps["schema"] = {
        "title": "Estructura de la tabla ventas",
        "detail": "La tabla incluye UUID, país, fecha, cliente, producto, cantidad, precio, total generado y moneda.",
        "command": "\\d ventas",
        "output": schema,
    }

    distributed = run("08_create_distributed_table", ["docker", "compose", "exec", "-T", "coordinator", "psql", "-X", "-U", "postgres", "-d", DB, "-P", "pager=off", "-c", "SELECT create_distributed_table('ventas', 'pais', shard_count := 32);"])
    shards = psql("08_verificacion_shards", "SELECT s.shardid, s.logicalrelid::regclass AS tabla, p.nodename AS pais_worker, p.nodeport AS puerto, s.shardminvalue AS rango_min, s.shardmaxvalue AS rango_max FROM pg_dist_shard s JOIN pg_dist_shard_placement p USING (shardid) WHERE s.logicalrelid = 'ventas'::regclass ORDER BY p.nodename, s.shardid;")
    country_shards = psql("08_shards_por_pais", "WITH country_shards AS (SELECT pais, get_shard_id_for_distribution_column('ventas', pais) AS shardid FROM (VALUES ('Ecuador'), ('Colombia'), ('Perú'), ('Chile'), ('Argentina')) countries(pais)) SELECT c.pais, c.shardid, p.nodename AS worker FROM country_shards c JOIN pg_dist_shard_placement p USING (shardid) ORDER BY c.pais;")
    steps["distribution"] = {
        "title": "Distribución por país y verificación de shards",
        "detail": "Citus crea 32 shards. Cada valor de país se enruta a un shard; las cinco claves coinciden en tres shards por el hash de 32 intervalos.",
        "command": "SELECT create_distributed_table('ventas', 'pais', shard_count := 32);\nSELECT ... FROM pg_dist_shard JOIN pg_dist_shard_placement;",
        "output": distributed + "\n\nUBICACIÓN DE LOS SHARDS QUE CONTIENEN LOS PAÍSES\n" + country_shards + "\n\nEl catálogo completo de los 32 intervalos se conserva en evidence/salidas/08_verificacion_shards.txt.",
    }

    seed = run("09_generar_datos", ["docker", "compose", "exec", "-T", "coordinator", "psql", "-X", "-U", "postgres", "-d", DB, "-v", "ON_ERROR_STOP=1", "-P", "pager=off", "-f", "/scripts/04_seed.sql"])
    count = psql("09_count", "SELECT COUNT(*) AS total_ventas FROM ventas;")
    counts_by_country = psql("09_count_by_country", "SELECT pais, moneda, COUNT(*) AS registros FROM ventas GROUP BY pais, moneda ORDER BY pais;")
    sample = psql("09_sample", "SELECT id_venta, pais, fecha_venta::date AS fecha, producto, cantidad, total, moneda FROM ventas ORDER BY pais, id_venta LIMIT 5;")
    steps["seed"] = {
        "title": "Carga de 10 000 datos sintéticos",
        "detail": "El script asigna UUID y genera ventas reproducibles para Ecuador, Colombia, Perú, Chile y Argentina.",
        "command": "psql -f /scripts/04_seed.sql; SELECT COUNT(*) FROM ventas;",
        "output": seed + "\n\nCONTEO TOTAL\n" + count + "\n\nREGISTROS POR PAÍS\n" + counts_by_country,
    }
    steps["sample"] = {
        "title": "Muestra de ventas insertadas",
        "detail": "Cada venta tiene un UUID y conserva el país y su moneda en el mismo registro.",
        "command": "SELECT id_venta, pais, fecha_venta, cliente, producto, categoria, cantidad, precio_unitario, total, moneda FROM ventas LIMIT 5;",
        "output": sample,
    }

    q1 = psql("10_consulta_ventas_pais", "SELECT pais, moneda, COUNT(*) AS total_transacciones, SUM(cantidad) AS unidades_vendidas, SUM(total) AS monto_total FROM ventas GROUP BY pais, moneda ORDER BY pais;")
    steps["query1"] = {
        "title": "Consulta 1 · ventas totales por país",
        "detail": "La suma se agrupa también por moneda local para no sumar importes en divisas diferentes como si fueran equivalentes.",
        "command": "SELECT pais, moneda, COUNT(*), SUM(cantidad), SUM(total) FROM ventas GROUP BY pais, moneda;",
        "output": q1,
    }

    q2 = psql("11_consulta_top_productos", "SELECT producto, categoria, SUM(cantidad) AS unidades_vendidas, COUNT(*) AS total_pedidos FROM ventas GROUP BY producto, categoria ORDER BY unidades_vendidas DESC, producto LIMIT 5;")
    steps["query2"] = {
        "title": "Consulta 2 · top 5 productos",
        "detail": "Se ordenan los productos por unidades vendidas y se muestran pedidos y categoría.",
        "command": "SELECT producto, categoria, SUM(cantidad) AS unidades_vendidas, COUNT(*) AS total_pedidos FROM ventas GROUP BY producto, categoria ORDER BY unidades_vendidas DESC LIMIT 5;",
        "output": q2,
    }

    q3 = psql("12_consulta_ecuador", "SELECT id_venta, pais, fecha_venta::date AS fecha, producto, cantidad, total, moneda FROM ventas WHERE pais = 'Ecuador' ORDER BY fecha_venta DESC, id_venta LIMIT 5;")
    steps["query3"] = {
        "title": "Consulta 3 · ventas filtradas de Ecuador",
        "detail": "El filtro usa la columna de distribución para que Citus enrute la consulta al shard correspondiente.",
        "command": "SELECT id_venta, pais, fecha_venta, cliente, producto, cantidad, total, moneda FROM ventas WHERE pais = 'Ecuador' ORDER BY fecha_venta DESC LIMIT 5;",
        "output": q3,
    }

    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8").splitlines()
    steps["compose_file"] = {
        "title": "Archivo docker-compose.yml",
        "detail": "Servicios, nombres de los cinco workers, configuración de Citus y mapeo de red del coordinador.",
        "command": "docker-compose.yml · configuración utilizada en esta ejecución",
        "output": "\n".join(f"{i+1:03d}  {line}" for i, line in enumerate(compose[:134])),
    }
    steps["compose_network_file"] = {
        "title": "Configuración de las cinco LAN",
        "detail": "Cada LAN define una subred /24 distinta; el coordinador dispone de una interfaz en cada red.",
        "command": "docker-compose.yml · sección networks",
        "output": "\n".join(f"{i+1:03d}  {line}" for i, line in enumerate(compose[134:], start=134)),
    }

    (EVIDENCE / "pasos.json").write_text(json.dumps(steps, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Evidencia guardada en {EVIDENCE}; pasos documentados: {len(steps)}")


if __name__ == "__main__":
    main()
