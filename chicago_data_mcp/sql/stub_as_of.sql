-- Stand-in `*_as_of` functions and their tables (#49), just enough for the fixture dataset to prove
-- the 5 as-of edge cases of #28 through the read-only role. The real functions land with #32's
-- tickets; delete each `stub_*` here when its real counterpart lands. Runs after grants.sql, whose
-- global default privileges keep PUBLIC from executing these, so each needs its own GRANT below.

-- One row per licence record. `status` is 'issued' for a licence term or 'C_LOC' for a change of
-- location (a Relocation); `recorded_on` is when the record became visible (ADR 0001).
CREATE TABLE stub_licence_terms (
    business_id TEXT NOT NULL REFERENCES businesses (business_id),
    status TEXT NOT NULL CHECK (status IN ('issued', 'C_LOC')),
    term_start DATE,
    term_end DATE,
    recorded_on DATE NOT NULL
);

-- NULL `trips_per_km2_month` is a Tract the city masks for privacy.
CREATE TABLE stub_rideshare_tract (
    tract_geoid TEXT PRIMARY KEY REFERENCES tract_community_area (tract_geoid),
    trips_per_km2_month REAL
);

CREATE TABLE stub_rideshare_community_area (
    community_area_id INT PRIMARY KEY REFERENCES community_areas (id),
    trips_per_km2_month REAL NOT NULL
);

-- Reads only records visible on `as_of` (ADR 0001), so a backdated renewal cannot leak in early.
-- Only a C_LOC recorded during the first term relocates the Opening: a later move happens after
-- its outcome is already decided. The last label is 'not_renewed', not 'closure', because it is
-- provisional: a renewal recorded later can still turn it into a Survival (ADR 0001).
CREATE FUNCTION stub_opening_outcome_as_of(p_business_id TEXT, as_of DATE) RETURNS TEXT AS $$
    WITH visible AS (
        SELECT * FROM stub_licence_terms
        WHERE stub_licence_terms.business_id = p_business_id AND stub_licence_terms.recorded_on < as_of
    ),
    first_term AS (
        SELECT term_start, term_end FROM visible WHERE status = 'issued' ORDER BY term_start LIMIT 1
    )
    SELECT CASE
        WHEN NOT EXISTS (SELECT 1 FROM first_term) THEN NULL
        WHEN EXISTS (
            SELECT 1 FROM visible, first_term
            WHERE visible.status = 'C_LOC' AND visible.recorded_on BETWEEN first_term.term_start AND first_term.term_end
        ) THEN 'relocation'
        WHEN (SELECT term_end FROM first_term) + INTERVAL '12 months' >= as_of THEN 'wait_not_ended'
        WHEN EXISTS (
            SELECT 1 FROM visible, first_term
            WHERE visible.status = 'issued' AND visible.term_start = first_term.term_end + 1
        ) THEN 'survival'
        ELSE 'not_renewed'
    END;
$$ LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp;

-- A Relocation or an unfinished wait has no outcome to learn from, so neither is a Lookalike.
CREATE FUNCTION stub_lookalike_pool_as_of(p_category TEXT, as_of DATE)
RETURNS TABLE (business_id TEXT, outcome TEXT) AS $$
    SELECT pool.business_id, pool.outcome
    FROM (
        SELECT businesses.business_id, stub_opening_outcome_as_of(businesses.business_id, as_of) AS outcome
        FROM businesses
        WHERE businesses.category = p_category
    ) AS pool
    WHERE pool.outcome IN ('survival', 'not_renewed');
$$ LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp;

-- `as_of` is accepted, not used, by the stub: it holds one rideshare figure per area.
CREATE FUNCTION stub_rideshare_as_of(tract TEXT, as_of DATE)
RETURNS TABLE (trips_per_km2_month REAL, fallback TEXT) AS $$
    SELECT COALESCE(stub_rideshare_tract.trips_per_km2_month, stub_rideshare_community_area.trips_per_km2_month),
        CASE WHEN stub_rideshare_tract.trips_per_km2_month IS NULL THEN 'community_area' END
    FROM stub_rideshare_tract
    JOIN tract_community_area ON tract_community_area.tract_geoid = stub_rideshare_tract.tract_geoid
    LEFT JOIN stub_rideshare_community_area
        ON stub_rideshare_community_area.community_area_id = tract_community_area.community_area_id
    WHERE stub_rideshare_tract.tract_geoid = tract;
$$ LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp;

GRANT EXECUTE ON FUNCTION stub_opening_outcome_as_of(TEXT, DATE) TO app_readonly;
GRANT EXECUTE ON FUNCTION stub_lookalike_pool_as_of(TEXT, DATE) TO app_readonly;
GRANT EXECUTE ON FUNCTION stub_rideshare_as_of(TEXT, DATE) TO app_readonly;
