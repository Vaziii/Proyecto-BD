"""Compare local, distributed, colocated and non-colocated query execution."""

from __future__ import annotations

import json
import os
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path

import psycopg

DB_URL = os.environ["DATABASE_URL"]
REPEATS = max(1, int(os.getenv("BENCHMARK_REPEATS", "3")))
START = "2024-01-01 00:00:00+00"
END = "2026-01-01 00:00:00+00"

SALES_LOCAL = """
SELECT date_trunc('month', s.sold_at)::date AS month,
       count(DISTINCT s.sale_id) AS sales_count,
       sum(i.quantity * i.unit_price)::numeric(16,2) AS revenue
FROM sales_local s
JOIN sale_items_local i ON i.sale_id = s.sale_id
WHERE s.sold_at >= %s AND s.sold_at < %s
GROUP BY 1 ORDER BY 1
"""
SALES_DISTRIBUTED = """
SELECT date_trunc('month', s.sold_at)::date AS month,
       count(DISTINCT s.sale_id) AS sales_count,
       sum(i.quantity * i.unit_price)::numeric(16,2) AS revenue
FROM sales s
JOIN sale_items i ON i.customer_id = s.customer_id AND i.sale_id = s.sale_id
WHERE s.sold_at >= %s AND s.sold_at < %s
GROUP BY 1 ORDER BY 1
"""

JOIN_SQL = """
SELECT s.store_id,
       sum(i.quantity * i.unit_price)::numeric(16,2) AS revenue
FROM {sales_table} s
JOIN {items_table} i
  ON i.customer_id = s.customer_id AND i.sale_id = s.sale_id
GROUP BY s.store_id
ORDER BY s.store_id
"""


def ensure_uncolocated_copies(cur: psycopg.Cursor) -> None:
    cur.execute("DROP TABLE IF EXISTS sale_items_nc")
    cur.execute("DROP TABLE IF EXISTS sales_nc")
    cur.execute("CREATE TABLE sales_nc (LIKE sales INCLUDING ALL)")
    cur.execute("CREATE TABLE sale_items_nc (LIKE sale_items INCLUDING ALL)")
    cur.execute("INSERT INTO sales_nc SELECT * FROM sales_local")
    cur.execute("INSERT INTO sale_items_nc SELECT * FROM sale_items_local")
    cur.execute(
        "SELECT create_distributed_table('sales_nc', 'customer_id', shard_count => 32, colocate_with => 'none')"
    )
    cur.execute(
        "SELECT create_distributed_table('sale_items_nc', 'customer_id', shard_count => 32, colocate_with => 'none')"
    )


def timed(cur: psycopg.Cursor, sql: str, params=()) -> tuple[float, list[dict]]:
    start = time.perf_counter()
    rows = cur.execute(sql, params).fetchall()
    elapsed = (time.perf_counter() - start) * 1000
    return elapsed, rows


def run_repeats(cur: psycopg.Cursor, sql: str, params=()) -> dict:
    values = []
    result_rows = []
    for _ in range(REPEATS):
        elapsed, result_rows = timed(cur, sql, params)
        values.append(round(elapsed, 2))
    return {"median_ms": round(statistics.median(values), 2), "runs_ms": values, "rows_returned": len(result_rows)}


def main() -> None:
    with psycopg.connect(DB_URL, row_factory=psycopg.rows.dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) AS n FROM sales")
            count = cur.fetchone()["n"]
            if count < 500_000:
                raise RuntimeError(f"La base tiene {count:,} ventas; se requieren al menos 500,000.")
            item_count = cur.execute("SELECT count(*) AS n FROM sale_items").fetchone()["n"]

            # Refresh the coordinator baseline so later API inserts are included in every comparison.
            cur.execute("TRUNCATE sales_local, sale_items_local")
            cur.execute("INSERT INTO sales_local SELECT * FROM sales")
            cur.execute("INSERT INTO sale_items_local SELECT * FROM sale_items")
            conn.commit()
            ensure_uncolocated_copies(cur)
            conn.commit()
            cur.execute("SET citus.enable_repartition_joins = on")

            results = {
                "created_at_utc": datetime.now(timezone.utc).isoformat(),
                "dataset": {"sales": count, "sale_items": item_count, "customers": 50_000, "shards": 32, "workers": 5, "replication_factor": 2},
                "repeats": REPEATS,
                "time_unit": "ms",
                "single_node_local": run_repeats(cur, SALES_LOCAL, (START, END)),
                "citus_distributed": run_repeats(cur, SALES_DISTRIBUTED, (START, END)),
                "join_colocated": run_repeats(cur, JOIN_SQL.format(sales_table="sales", items_table="sale_items")),
                "join_not_colocated": run_repeats(cur, JOIN_SQL.format(sales_table="sales_nc", items_table="sale_items_nc")),
            }

            local_revenue = cur.execute(
                "SELECT store_id, sum(i.quantity * i.unit_price)::numeric(16,2) AS revenue "
                "FROM sales_local s JOIN sale_items_local i ON i.sale_id=s.sale_id "
                "GROUP BY store_id ORDER BY store_id"
            ).fetchall()
            dist_revenue = cur.execute(JOIN_SQL.format(sales_table="sales", items_table="sale_items")).fetchall()
            results["results_match"] = [dict(row) for row in local_revenue] == [dict(row) for row in dist_revenue]
            results["interpretation"] = (
                "The timings describe this five-worker cluster with replication factor 2 on one host. They are a local lab result, "
                "not a forecast for separate production machines."
            )

            output = Path("/evidence/benchmark_latest.json")
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(json.dumps(results, indent=2, default=str), encoding="utf-8")
            print(json.dumps(results, indent=2, default=str), flush=True)


if __name__ == "__main__":
    main()
