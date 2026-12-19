-- Runs last (20_), after the postgis image's own 10_postgis.sh: that script adds postgis_topology,
-- fuzzystrmatch and postgis_tiger_geocoder after grants.sql, and they, like postgis's
-- spatial_ref_sys, grant to PUBLIC, which app_readonly inherits. Revoke every PUBLIC privilege
-- outside the system schemas, so app_readonly keeps only its own grants.
DO $$
DECLARE
    s TEXT;
BEGIN
    FOR s IN SELECT nspname FROM pg_namespace WHERE nspname NOT LIKE 'pg\_%' AND nspname <> 'information_schema' LOOP
        EXECUTE format('REVOKE ALL ON SCHEMA %I FROM PUBLIC', s);
        EXECUTE format('REVOKE ALL ON ALL TABLES IN SCHEMA %I FROM PUBLIC', s);
        EXECUTE format('REVOKE ALL ON ALL SEQUENCES IN SCHEMA %I FROM PUBLIC', s);
        EXECUTE format('REVOKE ALL ON ALL FUNCTIONS IN SCHEMA %I FROM PUBLIC', s);
    END LOOP;
END
$$;
