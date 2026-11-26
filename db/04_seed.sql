WITH countries(country_order, pais, moneda) AS (
    VALUES
        (1, 'Ecuador', 'USD'),
        (2, 'Colombia', 'COP'),
        (3, 'Perú', 'PEN'),
        (4, 'Chile', 'CLP'),
        (5, 'Argentina', 'ARS')
),
products(product_order, producto, categoria, rango_inicio, rango_fin) AS (
    VALUES
        (1, 'Laptop Pro 16', 'Computo', 0, 20),
        (2, 'Teclado Mecanico RGB', 'Perifericos', 20, 35),
        (3, 'Monitor 4K Ultra', 'Pantallas', 35, 50),
        (4, 'Router Empresarial', 'Redes', 50, 60),
        (5, 'Mouse Inalambrico', 'Perifericos', 60, 70),
        (6, 'Tablet Studio', 'Movil', 70, 80),
        (7, 'Servidor Rack 2U', 'Infraestructura', 80, 85),
        (8, 'Camara IP Exterior', 'Seguridad', 85, 90),
        (9, 'SSD NVMe 2TB', 'Almacenamiento', 90, 95),
        (10, 'Dock USB-C Pro', 'Accesorios', 95, 100)
)
INSERT INTO public.ventas (pais, fecha_venta, cliente, producto, categoria, cantidad, precio_unitario, moneda)
SELECT
    c.pais,
    TIMESTAMPTZ '2025-01-01 09:00:00+00' + ((g.n % 365) * INTERVAL '1 day') + ((g.n % 9) * INTERVAL '1 hour'),
    'Cliente Internacional ' || LPAD((((g.n - 1) % 2500) + 1)::TEXT, 4, '0'),
    p.producto,
    p.categoria,
    ((g.n * p.product_order) % 8) + 1,
    (100 + ((g.n * 379) % 25000) / 100.0)::NUMERIC(12,2),
    c.moneda
FROM generate_series(1, 10000) AS g(n)
JOIN countries c ON c.country_order = ((g.n - 1) % 5) + 1
JOIN products p ON MOD(g.n * 37, 100) >= p.rango_inicio AND MOD(g.n * 37, 100) < p.rango_fin;
