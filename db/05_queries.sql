\echo 'CONSULTA 1: ventas totales por pais y moneda'
SELECT pais, moneda, COUNT(*) AS total_transacciones, SUM(cantidad) AS unidades_vendidas,
       SUM(total) AS monto_total
FROM ventas
GROUP BY pais, moneda
ORDER BY pais;

\echo 'CONSULTA 2: top 5 productos por unidades vendidas'
SELECT producto, categoria, SUM(cantidad) AS unidades_vendidas, COUNT(*) AS total_pedidos
FROM ventas
GROUP BY producto, categoria
ORDER BY unidades_vendidas DESC, producto
LIMIT 5;

\echo 'CONSULTA 3: cinco ventas mas recientes de Ecuador'
SELECT id_venta, pais, fecha_venta, cliente, producto, cantidad, precio_unitario, total, moneda
FROM ventas
WHERE pais = 'Ecuador'
ORDER BY fecha_venta DESC, id_venta
LIMIT 5;
