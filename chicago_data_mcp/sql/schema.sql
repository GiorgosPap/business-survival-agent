-- chicago-data-mcp schema (#28).
--
-- Raw tables hold the ingested data; every server-visible read goes through a `*_as_of`
-- function (#35), never a bare SELECT.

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
-- row became visible in the portal: a Business recorded on or after `as_of` is invisible (ADR 0001).
-- `ended_recorded_on` is the last licensed day over every loaded licence, so it knows of renewals
-- recorded later: never read it for a past `as_of`, read `licences` instead.
-- The names are the current ones, whatever the `as_of`: the portal puts them on every old record too,
-- so it does not say what a renamed Business was called before.
CREATE TABLE businesses (
    business_id TEXT PRIMARY KEY,
    legal_name TEXT NOT NULL,
    trading_name TEXT NOT NULL,
    category TEXT NOT NULL,
    address TEXT NOT NULL,
    location_h3 TEXT NOT NULL,
    community_area_id INT NOT NULL REFERENCES community_areas (id),
    recorded_on DATE NOT NULL,
    ended_recorded_on DATE,
    -- The address, normalised by chicago_data_mcp/address.py. NULL when it has no street number.
    street_number INT,
    street_direction TEXT,
    street_name TEXT,
    street_suffix TEXT,
    -- NULL when the first record is not an ISSUE: the Business moved here, or is older than the portal.
    opening_date DATE,
    opening_recorded_on DATE
);

CREATE INDEX businesses_street ON businesses (street_name, street_number);

-- One row per licence record. `ended_on` is the day a licence was cancelled or revoked before its
-- term ran out. No foreign key: a Business without coordinates has licences but no `businesses` row,
-- and its C_LOC record still says that another site moved there.
CREATE TABLE licences (
    licence_id TEXT PRIMARY KEY,
    business_id TEXT NOT NULL,
    account_number TEXT NOT NULL,
    licence_code TEXT NOT NULL,
    application_type TEXT NOT NULL,
    term_start DATE NOT NULL,
    term_end DATE NOT NULL,
    recorded_on DATE NOT NULL,
    ended_on DATE
);

CREATE INDEX licences_business ON licences (business_id);
CREATE INDEX licences_relocations ON licences (account_number) WHERE application_type = 'C_LOC';

CREATE INDEX businesses_trading_name_trgm ON businesses USING gin (trading_name gin_trgm_ops);
CREATE INDEX businesses_legal_name_trgm ON businesses USING gin (legal_name gin_trgm_ops);
CREATE INDEX community_areas_name_trgm ON community_areas USING gin (name gin_trgm_ops);

-- The first as_of that sees every loaded record: the day after the newest recording, because
-- only facts recorded strictly before as_of count (ADR 0001). NULL while no Business is loaded.
CREATE FUNCTION latest_data_date() RETURNS DATE AS $$
    SELECT GREATEST((SELECT max(recorded_on) FROM businesses), (SELECT max(recorded_on) FROM licences)) + 1;
$$ LANGUAGE sql STABLE;

-- `as_of` is accepted, not used: the Community Area list and the number/name mapping do not
-- change day to day. The parameter exists so every server-visible function shares the one
-- `*_as_of` naming pattern (#35).
CREATE FUNCTION resolve_area_as_of(query TEXT, as_of DATE) RETURNS TABLE (id INT, name TEXT, score REAL) AS $$
    SELECT community_areas.id, community_areas.name,
        CASE
            WHEN query ~ '^[0-9]+$' AND community_areas.id = query::NUMERIC THEN 1.0::REAL
            ELSE similarity(community_areas.name, query)
        END AS score
    FROM community_areas;
$$ LANGUAGE sql STABLE;

-- Also accepts and ignores `as_of`: the Tract -> Community Area mapping is static.
CREATE FUNCTION community_area_for_tract_as_of(tract TEXT, as_of DATE) RETURNS TABLE (id INT, name TEXT) AS $$
    SELECT community_areas.id, community_areas.name
    FROM tract_community_area
    JOIN community_areas ON community_areas.id = tract_community_area.community_area_id
    WHERE tract_community_area.tract_geoid = tract;
$$ LANGUAGE sql STABLE;

-- The `%` operator can use the trigram indexes; comparing similarity() with a number reads every row.
-- It takes its threshold from a setting, made here for this transaction only.
--
-- Only an expired licence gets the late-renewal days: no renewal follows a revocation or a Relocation.
-- A licence whose term has not started yet counts as active, because it has not ended.
CREATE FUNCTION find_business_as_of(
    name_query TEXT, p_community_area_id INT, p_min_score REAL, p_late_renewal_days INT, as_of DATE
)
RETURNS TABLE (business_id TEXT, category TEXT, address TEXT, location_h3 TEXT, status_on_as_of TEXT, trading_name TEXT, score REAL) AS $$
BEGIN
    PERFORM set_config('pg_trgm.similarity_threshold', p_min_score::TEXT, true);
    RETURN QUERY
    SELECT businesses.business_id, businesses.category, businesses.address, businesses.location_h3,
        CASE
            WHEN EXISTS (
                SELECT 1 FROM licences
                WHERE licences.business_id = businesses.business_id
                    AND licences.recorded_on < as_of
                    AND licences.term_end >= as_of - p_late_renewal_days
                    AND (licences.ended_on IS NULL OR licences.ended_on >= as_of)
                    AND NOT EXISTS (
                        SELECT 1 FROM licences AS relocation
                        WHERE relocation.application_type = 'C_LOC'
                            AND relocation.account_number = licences.account_number
                            AND relocation.business_id <> licences.business_id
                            AND relocation.licence_code = licences.licence_code
                            AND relocation.recorded_on < as_of
                            AND relocation.term_start <= as_of
                            AND relocation.term_start > licences.term_start
                            AND relocation.term_start <= licences.term_end + 30
                    )
            ) THEN 'active'
            ELSE 'ended'
        END AS status_on_as_of,
        businesses.trading_name,
        GREATEST(similarity(businesses.trading_name, name_query), similarity(businesses.legal_name, name_query)) AS score
    FROM businesses
    WHERE (businesses.trading_name % name_query OR businesses.legal_name % name_query)
        AND businesses.recorded_on < as_of
        AND (p_community_area_id IS NULL OR businesses.community_area_id = p_community_area_id);
END;
$$ LANGUAGE plpgsql;

-- What the portal showed on `as_of`: a renewal recorded later is absent, and a cancellation or
-- revocation dated later has not cut the term short yet (ADR 0001).
CREATE FUNCTION licences_as_of(as_of DATE)
RETURNS TABLE (business_id TEXT, account_number TEXT, licence_code TEXT, application_type TEXT, term_start DATE, term_end DATE) AS $$
    SELECT licences.business_id, licences.account_number, licences.licence_code, licences.application_type, licences.term_start,
        CASE WHEN licences.ended_on < as_of THEN LEAST(licences.term_end, licences.ended_on) ELSE licences.term_end END
    FROM licences
    WHERE licences.recorded_on < as_of;
$$ LANGUAGE sql STABLE;

-- One row per unbroken licence spell of each walk-in Business on a stretch of street. A gap of up to
-- a year does not break a spell, because only a longer one is a Lapse (GLOSSARY.md). `lapsed` marks a
-- spell that a later one follows. `relocated` marks a last spell that ends in a C_LOC to another site.
-- A NULL direction or suffix, on either side, matches any.
CREATE FUNCTION street_spells_as_of(
    p_street_name TEXT, p_direction TEXT, p_suffix TEXT, p_from INT, p_to INT, p_exclude TEXT[], as_of DATE
)
RETURNS TABLE (
    business_id TEXT, category TEXT, street_direction TEXT, opening_date DATE,
    spell_end DATE, lapsed BOOLEAN, relocated BOOLEAN
) AS $$
    WITH site AS (
        SELECT * FROM businesses
        WHERE businesses.street_name = p_street_name
            AND businesses.street_number BETWEEN p_from AND p_to
            AND (p_direction IS NULL OR businesses.street_direction IS NULL OR businesses.street_direction = p_direction)
            AND (p_suffix IS NULL OR businesses.street_suffix IS NULL OR businesses.street_suffix = p_suffix)
            AND businesses.category <> 'other'
            AND businesses.business_id <> ALL (p_exclude)
    ),
    term AS (
        SELECT visible.*,
            max(visible.term_end) OVER (
                PARTITION BY visible.business_id ORDER BY visible.term_start, visible.term_end
                ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
            ) AS covered_until
        FROM licences_as_of(as_of) AS visible
        JOIN site ON site.business_id = visible.business_id
        WHERE visible.term_start < as_of
    ),
    numbered AS (
        SELECT term.*, count(*) FILTER (WHERE term.term_start > term.covered_until + 365) OVER (
            PARTITION BY term.business_id ORDER BY term.term_start, term.term_end
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ) AS spell
        FROM term
    ),
    spell AS (
        SELECT numbered.business_id, numbered.account_number, numbered.spell,
            min(numbered.term_start) AS spell_start, max(numbered.term_end) AS spell_end,
            array_agg(DISTINCT numbered.licence_code) AS licence_codes,
            numbered.spell < max(numbered.spell) OVER (PARTITION BY numbered.business_id) AS lapsed
        FROM numbered
        GROUP BY numbered.business_id, numbered.account_number, numbered.spell
    )
    SELECT site.business_id, site.category, site.street_direction,
        CASE WHEN site.opening_recorded_on < as_of THEN site.opening_date END,
        spell.spell_end, spell.lapsed,
        NOT spell.lapsed AND EXISTS (
            SELECT 1 FROM licences_as_of(as_of) AS move
            WHERE move.application_type = 'C_LOC'
                AND move.account_number = spell.account_number
                AND move.business_id <> spell.business_id
                AND move.licence_code = ANY (spell.licence_codes)
                AND move.term_start > spell.spell_start
                AND move.term_start <= spell.spell_end + 30
        )
    FROM spell
    JOIN site ON site.business_id = spell.business_id;
$$ LANGUAGE sql STABLE;
