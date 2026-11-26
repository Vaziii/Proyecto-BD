DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_dist_node WHERE nodename = 'worker-ecuador' AND nodeport = 5432 AND isactive) THEN
        PERFORM citus_add_node('worker-ecuador', 5432);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_dist_node WHERE nodename = 'worker-colombia' AND nodeport = 5432 AND isactive) THEN
        PERFORM citus_add_node('worker-colombia', 5432);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_dist_node WHERE nodename = 'worker-peru' AND nodeport = 5432 AND isactive) THEN
        PERFORM citus_add_node('worker-peru', 5432);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_dist_node WHERE nodename = 'worker-chile' AND nodeport = 5432 AND isactive) THEN
        PERFORM citus_add_node('worker-chile', 5432);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_dist_node WHERE nodename = 'worker-argentina' AND nodeport = 5432 AND isactive) THEN
        PERFORM citus_add_node('worker-argentina', 5432);
    END IF;
END
$$;
