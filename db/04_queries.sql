\pset pager off
\echo 'Ventas recientes: muestra'
SELECT sale_id, customer_id, store_id, sold_at, channel
FROM sales ORDER BY sold_at DESC LIMIT 10;

\echo 'Consulta por rango de fechas'
SELECT s.store_id, st.store_name, count(*) AS sales_count,
       sum(i.quantity * i.unit_price)::numeric(16,2) AS revenue
FROM sales s
JOIN sale_items i ON i.customer_id = s.customer_id AND i.sale_id = s.sale_id
JOIN stores st ON st.store_id = s.store_id
WHERE s.sold_at >= TIMESTAMPTZ '2024-01-01 00:00:00+00'
  AND s.sold_at < TIMESTAMPTZ '2024-02-01 00:00:00+00'
GROUP BY s.store_id, st.store_name ORDER BY revenue DESC;

\echo 'Agregado mensual distribuido'
SELECT date_trunc('month', s.sold_at)::date AS month,
       count(DISTINCT (s.customer_id, s.sale_id)) AS sales,
       sum(i.quantity * i.unit_price)::numeric(16,2) AS revenue
FROM sales s
JOIN sale_items i ON i.customer_id = s.customer_id AND i.sale_id = s.sale_id
GROUP BY 1 ORDER BY 1;

\echo 'Join distribuido de ventas y detalle colocados'
SELECT s.store_id, sum(i.quantity * i.unit_price)::numeric(16,2) AS revenue
FROM sales s
JOIN sale_items i ON i.customer_id = s.customer_id AND i.sale_id = s.sale_id
GROUP BY s.store_id ORDER BY s.store_id;

\echo 'Join de detalle con tabla de referencia de productos'
SELECT p.category, sum(i.quantity)::bigint AS units,
       sum(i.quantity * i.unit_price)::numeric(16,2) AS revenue
FROM sale_items i JOIN products p USING (product_id)
GROUP BY p.category ORDER BY revenue DESC;
