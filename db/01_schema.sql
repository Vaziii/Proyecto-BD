CREATE EXTENSION IF NOT EXISTS citus;

CREATE TABLE IF NOT EXISTS public.ventas (
    id_venta UUID NOT NULL DEFAULT gen_random_uuid(),
    pais VARCHAR(50) NOT NULL,
    fecha_venta TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    cliente VARCHAR(120) NOT NULL,
    producto VARCHAR(120) NOT NULL,
    categoria VARCHAR(60) NOT NULL,
    cantidad INTEGER NOT NULL CHECK (cantidad > 0),
    precio_unitario NUMERIC(12,2) NOT NULL CHECK (precio_unitario > 0),
    total NUMERIC(14,2) GENERATED ALWAYS AS (cantidad * precio_unitario) STORED,
    moneda CHAR(3) NOT NULL DEFAULT 'USD',
    CONSTRAINT ventas_pkey PRIMARY KEY (id_venta, pais)
);

CREATE INDEX IF NOT EXISTS ventas_pais_fecha_idx ON public.ventas (pais, fecha_venta DESC);
CREATE INDEX IF NOT EXISTS ventas_producto_idx ON public.ventas (producto);
