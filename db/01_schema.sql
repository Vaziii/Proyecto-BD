\set ON_ERROR_STOP on
CREATE EXTENSION IF NOT EXISTS citus;

DO $$
DECLARE
  worker_name text;
BEGIN
  FOREACH worker_name IN ARRAY ARRAY[
    'worker-ecuador', 'worker-colombia', 'worker-peru', 'worker-chile', 'worker-argentina'
  ] LOOP
    IF NOT EXISTS (
      SELECT 1 FROM pg_dist_node
      WHERE nodename = worker_name AND nodeport = 5432
    ) THEN
      PERFORM citus_add_node(worker_name, 5432);
    END IF;
  END LOOP;
END
$$;

CREATE TABLE IF NOT EXISTS stores (
  store_id integer PRIMARY KEY,
  store_name text NOT NULL,
  city text NOT NULL,
  zone text NOT NULL
);

CREATE TABLE IF NOT EXISTS products (
  product_id integer PRIMARY KEY,
  product_name text NOT NULL,
  category text NOT NULL,
  unit_price numeric(10,2) NOT NULL CHECK (unit_price > 0)
);

CREATE TABLE IF NOT EXISTS customers (
  customer_id bigint PRIMARY KEY,
  full_name text NOT NULL,
  segment text NOT NULL,
  store_id integer NOT NULL,
  created_at date NOT NULL
);

CREATE TABLE IF NOT EXISTS sales (
  customer_id bigint NOT NULL,
  sale_id bigint NOT NULL,
  store_id integer NOT NULL,
  sold_at timestamptz NOT NULL,
  channel text NOT NULL,
  PRIMARY KEY (customer_id, sale_id)
);

CREATE TABLE IF NOT EXISTS sale_items (
  customer_id bigint NOT NULL,
  sale_id bigint NOT NULL,
  line_no smallint NOT NULL,
  product_id integer NOT NULL,
  quantity smallint NOT NULL CHECK (quantity > 0),
  unit_price numeric(10,2) NOT NULL CHECK (unit_price > 0),
  PRIMARY KEY (customer_id, sale_id, line_no)
);

-- Coordinator-only copies provide the local baseline for the benchmark.
CREATE TABLE IF NOT EXISTS sales_local (
  customer_id bigint NOT NULL,
  sale_id bigint NOT NULL PRIMARY KEY,
  store_id integer NOT NULL,
  sold_at timestamptz NOT NULL,
  channel text NOT NULL
);

CREATE TABLE IF NOT EXISTS sale_items_local (
  customer_id bigint NOT NULL,
  sale_id bigint NOT NULL,
  line_no smallint NOT NULL,
  product_id integer NOT NULL,
  quantity smallint NOT NULL,
  unit_price numeric(10,2) NOT NULL,
  PRIMARY KEY (sale_id, line_no)
);

CREATE SEQUENCE IF NOT EXISTS sales_sale_id_seq START WITH 500001;
CREATE INDEX IF NOT EXISTS customers_store_idx ON customers(store_id);
CREATE INDEX IF NOT EXISTS sales_customer_date_idx ON sales(customer_id, sold_at DESC);
CREATE INDEX IF NOT EXISTS sales_store_date_idx ON sales(store_id, sold_at DESC);
CREATE INDEX IF NOT EXISTS sale_items_sale_idx ON sale_items(customer_id, sale_id);
CREATE INDEX IF NOT EXISTS sales_local_store_date_idx ON sales_local(store_id, sold_at DESC);
CREATE INDEX IF NOT EXISTS sale_items_local_sale_idx ON sale_items_local(sale_id);

SELECT create_reference_table('stores')
WHERE NOT EXISTS (SELECT 1 FROM pg_dist_partition WHERE logicalrelid = 'stores'::regclass);
SELECT create_reference_table('products')
WHERE NOT EXISTS (SELECT 1 FROM pg_dist_partition WHERE logicalrelid = 'products'::regclass);

SET citus.shard_count = 32;
SET citus.shard_replication_factor = 2;
SELECT create_distributed_table('customers', 'customer_id', shard_count => 32, colocate_with => 'none')
WHERE NOT EXISTS (SELECT 1 FROM pg_dist_partition WHERE logicalrelid = 'customers'::regclass);
SELECT create_distributed_table('sales', 'customer_id', colocate_with => 'customers')
WHERE NOT EXISTS (SELECT 1 FROM pg_dist_partition WHERE logicalrelid = 'sales'::regclass);
SELECT create_distributed_table('sale_items', 'customer_id', colocate_with => 'sales')
WHERE NOT EXISTS (SELECT 1 FROM pg_dist_partition WHERE logicalrelid = 'sale_items'::regclass);

-- Relaciones del modelo: sales.customer_id -> customers.customer_id,
-- sale_items.(customer_id,sale_id) -> sales y sale_items.product_id -> products.
-- Citus 14 no admite FKs en tablas distribuidas con replication_factor > 1.
-- La API valida la existencia de clientes y productos antes de insertar y
-- las cargas masivas se generan a partir de claves existentes.

SELECT nodename, nodeport, isactive, noderole
FROM pg_dist_node
WHERE nodeid > 0
ORDER BY nodename;

SELECT table_name, citus_table_type, distribution_column, colocation_id, shard_count
FROM citus_tables
ORDER BY table_name;
