\pset pager off
\echo 'Workers registrados y activos'
SELECT nodename, nodeport, isactive, noderole
FROM pg_dist_node WHERE nodeid > 0 ORDER BY nodename;

\echo 'Tipo, columna de distribucion y shards'
SELECT table_name, citus_table_type, distribution_column, colocation_id, shard_count
FROM citus_tables ORDER BY table_name;

\echo 'Placements activos por tabla'
SELECT s.logicalrelid::regclass AS table_name,
       count(*) FILTER (WHERE p.shardstate = 1) AS active_placements,
       count(DISTINCT s.shardid) AS logical_shards,
       round(count(*) FILTER (WHERE p.shardstate = 1)::numeric /
             NULLIF(count(DISTINCT s.shardid), 0), 2) AS placements_per_shard
FROM pg_dist_shard s
LEFT JOIN pg_dist_placement p ON p.shardid = s.shardid
WHERE s.logicalrelid IN ('customers'::regclass, 'sales'::regclass, 'sale_items'::regclass)
GROUP BY s.logicalrelid ORDER BY table_name;

\echo 'Placements activos por worker'
SELECT nodename, count(*) AS placements
FROM citus_shards GROUP BY nodename ORDER BY nodename;

\echo 'Conteos de la carga de prueba'
SELECT (SELECT count(*) FROM customers) AS customers,
       (SELECT count(*) FROM sales) AS sales,
       (SELECT count(*) FROM sale_items) AS sale_items;
