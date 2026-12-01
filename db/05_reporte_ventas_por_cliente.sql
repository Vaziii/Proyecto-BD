-- Reporte de facturación por cliente sobre tablas distribuidas y colocadas.
SET citus.explain_all_tasks = on;
EXPLAIN (ANALYZE, COSTS OFF, SUMMARY OFF, VERBOSE)
SELECT
    c.customer_id,
    c.full_name,
    COUNT(DISTINCT s.sale_id) AS total_ventas,
    ROUND(SUM(si.quantity * si.unit_price)::numeric, 2) AS monto_total
FROM customers AS c
JOIN sales AS s
  ON s.customer_id = c.customer_id
JOIN sale_items AS si
  ON si.customer_id = s.customer_id
 AND si.sale_id = s.sale_id
GROUP BY c.customer_id, c.full_name
ORDER BY total_ventas DESC, monto_total DESC, c.customer_id
LIMIT 10;

SELECT
    c.customer_id,
    c.full_name,
    COUNT(DISTINCT s.sale_id) AS total_ventas,
    ROUND(SUM(si.quantity * si.unit_price)::numeric, 2) AS monto_total
FROM customers AS c
JOIN sales AS s
  ON s.customer_id = c.customer_id
JOIN sale_items AS si
  ON si.customer_id = s.customer_id
 AND si.sale_id = s.sale_id
GROUP BY c.customer_id, c.full_name
ORDER BY total_ventas DESC, monto_total DESC, c.customer_id
LIMIT 10;
