-- The role chicago-data-mcp connects with (#35): no SELECT on any table, no write of any kind,
-- EXECUTE only on the `*_as_of` functions and `latest_data_date`.

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_readonly') THEN
        CREATE ROLE app_readonly LOGIN PASSWORD 'app_readonly';
    END IF;
END
$$;

GRANT CONNECT ON DATABASE chicago TO app_readonly;
GRANT USAGE ON SCHEMA public TO app_readonly;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM app_readonly;
-- Postgres grants EXECUTE on every new function to PUBLIC by default, pg_trgm's included;
-- take that back so the grants below are the role's only callable functions.
REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA public FROM PUBLIC;
-- Global, not `IN SCHEMA public`: a per-schema default cannot take back a global one.
ALTER DEFAULT PRIVILEGES REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
GRANT EXECUTE ON FUNCTION latest_data_date() TO app_readonly;
GRANT EXECUTE ON FUNCTION resolve_area_as_of(TEXT, DATE) TO app_readonly;
GRANT EXECUTE ON FUNCTION community_area_for_tract_as_of(TEXT, DATE) TO app_readonly;
GRANT EXECUTE ON FUNCTION find_business_as_of(TEXT, INT, DATE) TO app_readonly;
