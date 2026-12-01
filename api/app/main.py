from __future__ import annotations

import os
import re
from decimal import Decimal
from pathlib import Path

import psycopg
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

DB_URL = os.environ["DATABASE_URL"]
STATIC_HOME = Path(__file__).parent / "static" / "index.html"
CUSTOMER_REPORT_HOME = Path(__file__).parent / "static" / "reporte-clientes.html"

CUSTOMER_SALES_SQL = """
SELECT c.customer_id, c.full_name,
       COUNT(DISTINCT s.sale_id) AS total_ventas,
       ROUND(SUM(si.quantity * si.unit_price)::numeric, 2) AS monto_total
FROM customers AS c
JOIN sales AS s ON s.customer_id = c.customer_id
JOIN sale_items AS si
  ON si.customer_id = s.customer_id
 AND si.sale_id = s.sale_id
GROUP BY c.customer_id, c.full_name
ORDER BY total_ventas DESC, monto_total DESC, c.customer_id
"""

app = FastAPI(
    title="Ventas B1",
    description="API para un supermercado con PostgreSQL distribuido mediante Citus.",
    version="1.0.0",
)


class SaleItemInput(BaseModel):
    product_id: int = Field(gt=0)
    quantity: int = Field(gt=0, le=50)


class SaleInput(BaseModel):
    customer_id: int = Field(gt=0)
    items: list[SaleItemInput] = Field(min_length=1, max_length=10)


def connection() -> psycopg.Connection:
    return psycopg.connect(DB_URL, row_factory=psycopg.rows.dict_row)


@app.get("/", include_in_schema=False)
def home() -> FileResponse:
    return FileResponse(STATIC_HOME)


@app.get("/reporte-clientes", include_in_schema=False)
def customer_report_page() -> FileResponse:
    return FileResponse(CUSTOMER_REPORT_HOME)


@app.get("/api/health")
def health() -> dict:
    try:
        with connection() as conn, conn.cursor() as cur:
            cur.execute("SELECT extversion FROM pg_extension WHERE extname = 'citus'")
            citus = cur.fetchone()
            cur.execute(
                "SELECT nodename, nodeport, isactive FROM pg_dist_node "
                "WHERE nodeid > 0 ORDER BY nodename"
            )
            workers = cur.fetchall()
            cur.execute("SELECT count(*) AS count FROM sales")
            sale_count = cur.fetchone()["count"]
            return {
                "status": "ok",
                "citus_version": citus["extversion"] if citus else None,
                "sales": sale_count,
                "workers": workers,
            }
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail=f"No se pudo consultar el cluster: {exc}") from exc


@app.get("/api/stats")
def stats() -> dict:
    with connection() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT (SELECT count(*) FROM stores) AS stores,
                   (SELECT count(*) FROM products) AS products,
                   (SELECT count(*) FROM customers) AS customers,
                   (SELECT count(*) FROM sales) AS sales,
                   (SELECT count(*) FROM sale_items) AS sale_items,
                   (SELECT coalesce(sum(quantity * unit_price), 0)::numeric(16,2) FROM sale_items) AS revenue
            """
        )
        return cur.fetchone()


@app.get("/api/cluster")
def cluster_layout() -> dict:
    with connection() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT nodename, nodeport, isactive, noderole "
            "FROM pg_dist_node WHERE nodeid > 0 ORDER BY nodename"
        )
        workers = cur.fetchall()
        cur.execute(
            "SELECT table_name, citus_table_type, distribution_column, colocation_id, shard_count "
            "FROM citus_tables ORDER BY table_name"
        )
        tables = cur.fetchall()
        cur.execute(
            "SELECT nodename, count(*) AS shard_placements "
            "FROM citus_shards GROUP BY nodename ORDER BY nodename"
        )
        placements = cur.fetchall()
        return {"workers": workers, "tables": tables, "placements": placements}


@app.get("/api/sales")
def list_sales(
    customer_id: int | None = Query(default=None, gt=0),
    store_id: int | None = Query(default=None, gt=0),
    start_date: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    end_date: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    limit: int = Query(default=20, ge=1, le=100),
) -> list[dict]:
    clauses = []
    params: list[int] = []
    if customer_id is not None:
        clauses.append("s.customer_id = %s")
        params.append(customer_id)
    if store_id is not None:
        clauses.append("s.store_id = %s")
        params.append(store_id)
    if start_date is not None:
        clauses.append("s.sold_at >= %s::date")
        params.append(start_date)
    if end_date is not None:
        clauses.append("s.sold_at < (%s::date + INTERVAL '1 day')")
        params.append(end_date)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(limit)
    with connection() as conn, conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT s.sale_id, s.customer_id, c.full_name, s.store_id, st.store_name,
                   s.sold_at, s.channel,
                   coalesce(sum(i.quantity * i.unit_price), 0)::numeric(12,2) AS total
            FROM sales s
            JOIN customers c ON c.customer_id = s.customer_id
            JOIN stores st ON st.store_id = s.store_id
            LEFT JOIN sale_items i ON i.customer_id = s.customer_id AND i.sale_id = s.sale_id
            {where}
            GROUP BY s.sale_id, s.customer_id, c.full_name, s.store_id, st.store_name, s.sold_at, s.channel
            ORDER BY s.sold_at DESC
            LIMIT %s
            """,
            params,
        )
        return cur.fetchall()


@app.get("/api/benchmark")
def benchmark_results() -> dict:
    result_file = Path("/evidence/benchmark_latest.json")
    if not result_file.exists():
        return {"available": False, "message": "Ejecute scripts/run-benchmark.ps1 para generar resultados."}
    import json

    return {"available": True, **json.loads(result_file.read_text(encoding="utf-8"))}


@app.get("/api/analytics/monthly")
def monthly_sales() -> list[dict]:
    with connection() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT date_trunc('month', s.sold_at)::date AS month,
                   count(DISTINCT s.sale_id) AS sales,
                   sum(i.quantity * i.unit_price)::numeric(16,2) AS revenue
            FROM sales s
            JOIN sale_items i ON i.customer_id = s.customer_id AND i.sale_id = s.sale_id
            GROUP BY 1 ORDER BY 1
            """
        )
        return cur.fetchall()


@app.get("/api/analytics/customer-sales")
def customer_sales(limit: int = Query(default=10, ge=1, le=20)) -> dict:
    """Group distributed sales and item rows into a top-customer report."""
    limited_query = f"{CUSTOMER_SALES_SQL}\nLIMIT {int(limit)}"
    with connection() as conn, conn.cursor() as cur:
        cur.execute("SET citus.explain_all_tasks = on")
        cur.execute(f"EXPLAIN (COSTS OFF, VERBOSE)\n{limited_query}")
        plan_lines = [row["QUERY PLAN"] for row in cur.fetchall()]
        plan_text = "\n".join(plan_lines)
        task_match = re.search(r"Task Count:\s*(\d+)", plan_text)
        workers = sorted(set(re.findall(r"Node: host=([^\s]+)", plan_text)))

        cur.execute(limited_query)
        rows = cur.fetchall()
        cur.execute(
            "SELECT p.colocationid AS colocation_id, count(s.shardid)::int AS shard_count "
            "FROM pg_dist_partition AS p JOIN pg_dist_shard AS s "
            "ON s.logicalrelid = p.logicalrelid "
            "WHERE p.logicalrelid = 'sales'::regclass GROUP BY p.colocationid"
        )
        distribution = cur.fetchone()

    return {
        "rows": rows,
        "task_count": int(task_match.group(1)) if task_match else 0,
        "workers": workers,
        "shard_count": distribution["shard_count"],
        "colocation_id": distribution["colocation_id"],
    }


@app.get("/api/analytics/top-products")
def top_products(limit: int = Query(default=8, ge=1, le=20)) -> list[dict]:
    with connection() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT p.product_name, p.category,
                   sum(i.quantity)::bigint AS units,
                   sum(i.quantity * i.unit_price)::numeric(16,2) AS revenue
            FROM sale_items i JOIN products p USING (product_id)
            GROUP BY p.product_id, p.product_name, p.category
            ORDER BY revenue DESC LIMIT %s
            """,
            (limit,),
        )
        return cur.fetchall()


@app.post("/api/sales", status_code=201)
def create_sale(payload: SaleInput) -> dict:
    products_requested = {item.product_id for item in payload.items}
    with connection() as conn, conn.cursor() as cur:
        cur.execute("SELECT store_id FROM customers WHERE customer_id = %s", (payload.customer_id,))
        customer = cur.fetchone()
        if customer is None:
            raise HTTPException(status_code=404, detail="El cliente no existe.")

        cur.execute(
            "SELECT product_id, unit_price FROM products WHERE product_id = ANY(%s)",
            (list(products_requested),),
        )
        prices = {row["product_id"]: row["unit_price"] for row in cur.fetchall()}
        missing = products_requested - prices.keys()
        if missing:
            raise HTTPException(status_code=404, detail=f"Productos inexistentes: {sorted(missing)}")

        cur.execute("SELECT nextval('sales_sale_id_seq') AS sale_id")
        sale_id = cur.fetchone()["sale_id"]
        total = sum((prices[item.product_id] * item.quantity for item in payload.items), Decimal("0"))
        cur.execute(
            "INSERT INTO sales (customer_id, sale_id, store_id, sold_at, channel) "
            "VALUES (%s, %s, %s, now(), 'App')",
            (payload.customer_id, sale_id, customer["store_id"]),
        )
        cur.executemany(
            "INSERT INTO sale_items (customer_id, sale_id, line_no, product_id, quantity, unit_price) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            [
                (payload.customer_id, sale_id, line_no, item.product_id, item.quantity, prices[item.product_id])
                for line_no, item in enumerate(payload.items, start=1)
            ],
        )
        return {"sale_id": sale_id, "customer_id": payload.customer_id, "store_id": customer["store_id"], "total": total}
