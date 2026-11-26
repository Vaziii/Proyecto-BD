"""Create a repeatable synthetic supermarket workload for the course project."""

import os
import sys

import psycopg

DB_URL = os.environ["DATABASE_URL"]
STORE_ROWS = [
    (1, "Quito Centro", "Quito", "Sierra"),
    (2, "Quito Norte", "Quito", "Sierra"),
    (3, "Guayaquil Centro", "Guayaquil", "Costa"),
    (4, "Guayaquil Sur", "Guayaquil", "Costa"),
    (5, "Cuenca", "Cuenca", "Sierra"),
    (6, "Ambato", "Ambato", "Sierra"),
    (7, "Manta", "Manta", "Costa"),
    (8, "Loja", "Loja", "Sierra"),
    (9, "Ibarra", "Ibarra", "Sierra"),
    (10, "Machala", "Machala", "Costa"),
    (11, "Riobamba", "Riobamba", "Sierra"),
    (12, "Santo Domingo", "Santo Domingo", "Costa"),
]
CATEGORIES = ["Abarrotes", "Lacteos", "Bebidas", "Limpieza", "Frutas", "Panaderia", "Hogar", "Cuidado personal"]


def count_rows(cur, table: str) -> int:
    return cur.execute(f"SELECT count(*) AS n FROM {table}").fetchone()["n"]


def main() -> None:
    with psycopg.connect(DB_URL, row_factory=psycopg.rows.dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) AS n FROM sales")
            existing_sales = cur.fetchone()["n"]
            if existing_sales != 0 and existing_sales < 500_000:
                raise RuntimeError(
                    f"La tabla sales tiene {existing_sales:,} filas. Si la carga se interrumpio, "
                    "reinicie los volumenes con: docker compose down -v y vuelva a iniciar."
                )

            if count_rows(cur, "stores") == 0:
                cur.executemany(
                    "INSERT INTO stores (store_id, store_name, city, zone) VALUES (%s, %s, %s, %s)",
                    STORE_ROWS,
                )
                conn.commit()
                print(f"Sucursales cargadas: {len(STORE_ROWS)}", flush=True)

            if count_rows(cur, "products") == 0:
                products = [
                    (product_id, f"Producto {product_id:03d}", CATEGORIES[(product_id - 1) % len(CATEGORIES)], 1.25 + (product_id % 75) * 0.61)
                    for product_id in range(1, 81)
                ]
                cur.executemany(
                    "INSERT INTO products (product_id, product_name, category, unit_price) VALUES (%s, %s, %s, %s)",
                    products,
                )
                conn.commit()
                print(f"Productos cargados: {len(products)}", flush=True)

            if count_rows(cur, "customers") == 0:
                cur.execute(
                    """
                    INSERT INTO customers (customer_id, full_name, segment, store_id, created_at)
                    SELECT n,
                           'Cliente ' || lpad(n::text, 5, '0'),
                           CASE n % 4 WHEN 0 THEN 'Frecuente' WHEN 1 THEN 'Ocasional'
                                      WHEN 2 THEN 'Mayorista' ELSE 'Nuevo' END,
                           1 + ((n - 1) % 12),
                           DATE '2021-01-01' + (n % 1600)::integer
                    FROM generate_series(1, 50000) AS g(n)
                    """
                )
                conn.commit()
                print("Clientes cargados: 50,000", flush=True)

            if existing_sales == 0:
                cur.execute(
                    """
                    INSERT INTO sales (customer_id, sale_id, store_id, sold_at, channel)
                    SELECT customer_id,
                           n::bigint,
                           1 + ((customer_id - 1) % 12),
                           TIMESTAMPTZ '2024-01-01 08:00:00+00'
                             + ((n % 730)::integer * INTERVAL '1 day')
                             + ((n % 43200)::integer * INTERVAL '1 second'),
                           CASE n % 3 WHEN 0 THEN 'Tienda' WHEN 1 THEN 'Web' ELSE 'App' END
                    FROM (
                      SELECT n, 1 + ((n - 1) % 50000)::bigint AS customer_id
                      FROM generate_series(1, 500000) AS g(n)
                    ) source
                    """
                )
                conn.commit()
                with psycopg.connect(DB_URL, row_factory=psycopg.rows.dict_row) as verify_conn:
                    committed_sales = verify_conn.execute("SELECT count(*) AS n FROM sales").fetchone()["n"]
                if committed_sales != 500_000:
                    raise RuntimeError(f"La carga confirmo {committed_sales:,} ventas; se esperaban 500,000.")
                print("Ventas distribuidas cargadas: 500,000", flush=True)

            if count_rows(cur, "sale_items") == 0:
                cur.execute(
                    """
                    INSERT INTO sale_items (customer_id, sale_id, line_no, product_id, quantity, unit_price)
                    SELECT s.customer_id,
                           s.sale_id,
                           l.line_no::smallint,
                           p.product_id,
                           (1 + ((s.sale_id + l.line_no) % 4))::smallint,
                           p.unit_price
                    FROM sales s
                    CROSS JOIN LATERAL generate_series(1, 2) AS l(line_no)
                    JOIN products p
                      ON p.product_id = 1 + ((s.sale_id + l.line_no - 1) % 80)::integer
                    """
                )
                conn.commit()
                with psycopg.connect(DB_URL, row_factory=psycopg.rows.dict_row) as verify_conn:
                    committed_items = verify_conn.execute("SELECT count(*) AS n FROM sale_items").fetchone()["n"]
                if committed_items != 1_000_000:
                    raise RuntimeError(f"La carga confirmo {committed_items:,} lineas; se esperaban 1,000,000.")
                print("Detalle de ventas distribuido cargado: 1,000,000", flush=True)

            sales_count = count_rows(cur, "sales")
            item_count = count_rows(cur, "sale_items")
            if sales_count < 500_000 or item_count < 1_000_000:
                raise RuntimeError(f"Conteos inesperados: sales={sales_count:,}, sale_items={item_count:,}")

            local_sales = count_rows(cur, "sales_local")
            if local_sales == 0:
                cur.execute("INSERT INTO sales_local SELECT * FROM sales")
            elif local_sales < sales_count:
                cur.execute(
                    "INSERT INTO sales_local SELECT s.* FROM sales s "
                    "LEFT JOIN sales_local l ON l.sale_id=s.sale_id WHERE l.sale_id IS NULL"
                )

            local_items = count_rows(cur, "sale_items_local")
            if local_items == 0:
                cur.execute("INSERT INTO sale_items_local SELECT * FROM sale_items")
            elif local_items < item_count:
                cur.execute(
                    "INSERT INTO sale_items_local SELECT i.* FROM sale_items i "
                    "LEFT JOIN sale_items_local l ON l.sale_id=i.sale_id AND l.line_no=i.line_no "
                    "WHERE l.sale_id IS NULL"
                )

            cur.execute("SELECT setval('sales_sale_id_seq', 500000, true)")
            conn.commit()

            cur.execute("SELECT count(*) AS n FROM pg_dist_node WHERE nodeid > 0 AND isactive")
            worker_count = cur.fetchone()["n"]
            print(f"Verificacion final: {sales_count:,} ventas, {item_count:,} lineas, {worker_count} workers activos.", flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # show a useful message in Docker logs
        print(f"Error durante la carga: {exc}", file=sys.stderr, flush=True)
        raise
