-- chicago-data-mcp schema (#28).
--
-- Raw tables hold the ingested data; every server-visible read goes through a `*_as_of`
-- function (#35), never a bare SELECT. The read-only role in grants.sql is granted EXECUTE
-- on these functions only, never SELECT on the tables below. Each function is SECURITY
-- DEFINER, owned by the migrating (superuser) role, so it runs with that role's table
-- access rather than the caller's — otherwise `app_readonly` could call the function but
-- the function's own query would hit the same table-permission wall. A fixed `search_path`
-- keeps a caller from redirecting it to a same-named function in another schema.

CREATE EXTENSION IF NOT EXISTS pg_trgm;
-- The postgis image enables PostGIS only in the database it creates; a reset schema would lose it.
CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TABLE community_areas (
    id INT PRIMARY KEY CHECK (id BETWEEN 1 AND 77),
    name TEXT NOT NULL UNIQUE
);

CREATE TABLE tract_community_area (
    tract_geoid TEXT PRIMARY KEY,
    community_area_id INT NOT NULL REFERENCES community_areas (id)
);

-- One row per Business (#28 Glossary): a licence account at a site. `recorded_on` is when this
-- row became visible in the portal; `ended_recorded_on` is when an ending (expiry or revocation)
-- was recorded, which can trail the ending's effective date. Both drive the As-of Date (ADR 0001):
-- only what was recorded strictly before `as_of` counts, so a Business recorded on or after `as_of`
-- is invisible, and a backdated ending recorded on or after `as_of` still reads as active.
CREATE TABLE businesses (
    business_id TEXT PRIMARY KEY,
    legal_name TEXT NOT NULL,
    trading_name TEXT NOT NULL,
    category TEXT NOT NULL,
    address TEXT NOT NULL,
    location_h3 TEXT NOT NULL,
    community_area_id INT NOT NULL REFERENCES community_areas (id),
    recorded_on DATE NOT NULL,
    ended_recorded_on DATE
);

CREATE INDEX businesses_trading_name_trgm ON businesses USING gin (trading_name gin_trgm_ops);
CREATE INDEX businesses_legal_name_trgm ON businesses USING gin (legal_name gin_trgm_ops);
CREATE INDEX community_areas_name_trgm ON community_areas USING gin (name gin_trgm_ops);

-- The first as_of that sees every loaded record: the day after the newest recording, because
-- only facts recorded strictly before as_of count (ADR 0001). NULL while no Business is loaded.
CREATE FUNCTION latest_data_date() RETURNS DATE AS $$
    SELECT max(recorded_on) + 1 FROM businesses;
$$ LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp;

-- `as_of` is accepted, not used: the Community Area list and the number/name mapping do not
-- change day to day. The parameter exists so every server-visible function shares the one
-- `*_as_of` naming and grant pattern (#35).
CREATE FUNCTION resolve_area_as_of(query TEXT, as_of DATE) RETURNS TABLE (id INT, name TEXT, score REAL) AS $$
    SELECT community_areas.id, community_areas.name,
        CASE
            WHEN query ~ '^[0-9]+$' AND community_areas.id = query::INT THEN 1.0::REAL
            ELSE similarity(community_areas.name, query)
        END AS score
    FROM community_areas;
$$ LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp;

-- Also accepts and ignores `as_of`: the Tract -> Community Area mapping is static.
CREATE FUNCTION community_area_for_tract_as_of(tract TEXT, as_of DATE) RETURNS TABLE (id INT, name TEXT) AS $$
    SELECT community_areas.id, community_areas.name
    FROM tract_community_area
    JOIN community_areas ON community_areas.id = tract_community_area.community_area_id
    WHERE tract_community_area.tract_geoid = tract;
$$ LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp;

-- The filter parameter is `p_community_area_id`, not `community_area_id`: a same-named parameter
-- is shadowed by the `businesses.community_area_id` column in a plain SQL function, which would
-- silently turn the filter into a no-op.
CREATE FUNCTION find_business_as_of(name_query TEXT, p_community_area_id INT, as_of DATE)
RETURNS TABLE (business_id TEXT, category TEXT, address TEXT, location_h3 TEXT, status_on_as_of TEXT, trading_name TEXT, score REAL) AS $$
    SELECT businesses.business_id, businesses.category, businesses.address, businesses.location_h3,
        CASE
            WHEN businesses.ended_recorded_on IS NOT NULL AND businesses.ended_recorded_on < as_of THEN 'ended'
            ELSE 'active'
        END AS status_on_as_of,
        businesses.trading_name,
        GREATEST(similarity(businesses.trading_name, name_query), similarity(businesses.legal_name, name_query)) AS score
    FROM businesses
    WHERE businesses.recorded_on < as_of
        AND (p_community_area_id IS NULL OR businesses.community_area_id = p_community_area_id);
$$ LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp;
