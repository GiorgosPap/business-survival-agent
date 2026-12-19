"""The 5 as-of edge cases of the fixture dataset (#28 Testing Decisions), read as the read-only role.

The `stub_*_as_of` functions stand in for the real ones that #32's tickets own; delete each test
here once the tool that owns its edge case tests it through the MCP server.
"""

from datetime import date

import psycopg
from psycopg.rows import dict_row

AS_OF = date(2025, 6, 30)


def _query(readonly_database_url: str, sql: str, params: tuple) -> list[dict]:
    with psycopg.connect(readonly_database_url, autocommit=True, row_factory=dict_row) as conn:
        return conn.execute(sql, params).fetchall()


def _outcome(readonly_database_url: str, business_id: str, as_of: date) -> str | None:
    [row] = _query(
        readonly_database_url, "SELECT stub_opening_outcome_as_of(%s, %s) AS outcome", (business_id, as_of)
    )
    return row["outcome"]


def _lookalike_pool(readonly_database_url: str, category: str, as_of: date) -> dict[str, str]:
    rows = _query(readonly_database_url, "SELECT * FROM stub_lookalike_pool_as_of(%s, %s)", (category, as_of))
    return {row["business_id"]: row["outcome"] for row in rows}


def test_a_licence_recorded_after_as_of_is_invisible(readonly_database_url):
    assert _outcome(readonly_database_url, "biz-humboldt-bakery", AS_OF) is None
    assert "biz-humboldt-bakery" not in _lookalike_pool(readonly_database_url, "restaurants", date(2025, 7, 2))


def test_a_backdated_renewal_recorded_after_as_of_still_reads_not_renewed(readonly_database_url):
    assert _outcome(readonly_database_url, "biz-wicker-tacos", AS_OF) == "not_renewed"
    assert _outcome(readonly_database_url, "biz-wicker-tacos", date(2025, 8, 2)) == "survival"


def test_an_opening_whose_12_month_wait_has_not_ended_is_not_a_lookalike(readonly_database_url):
    assert _outcome(readonly_database_url, "biz-kedzie-noodles", AS_OF) == "wait_not_ended"
    assert "biz-kedzie-noodles" not in _lookalike_pool(readonly_database_url, "restaurants", AS_OF)


def test_a_c_loc_relocation_is_neither_a_survival_nor_a_closure(readonly_database_url):
    assert _outcome(readonly_database_url, "biz-armitage-grill", AS_OF) == "relocation"
    assert "biz-armitage-grill" not in _lookalike_pool(readonly_database_url, "restaurants", AS_OF)


def test_the_lookalike_pool_holds_only_openings_with_a_known_outcome(readonly_database_url):
    assert _lookalike_pool(readonly_database_url, "restaurants", AS_OF) == {
        "biz-logan-diner": "survival",
        "biz-wicker-tacos": "not_renewed",
    }


def test_an_unmasked_tract_reports_its_own_rideshare_figure(readonly_database_url):
    rows = _query(readonly_database_url, "SELECT * FROM stub_rideshare_as_of(%s, %s)", ("17031211700", AS_OF))

    assert rows == [{"trips_per_km2_month": 120.5, "fallback": None}]


def test_a_masked_tract_falls_back_to_its_community_area(readonly_database_url):
    rows = _query(readonly_database_url, "SELECT * FROM stub_rideshare_as_of(%s, %s)", ("17031230100", AS_OF))

    assert rows == [{"trips_per_km2_month": 80.0, "fallback": "community_area"}]


def test_the_read_only_role_cannot_read_the_stub_tables(readonly_database_url):
    for table in ("stub_licence_terms", "stub_rideshare_tract", "stub_rideshare_community_area"):
        try:
            _query(readonly_database_url, f"SELECT * FROM {table}", ())
        except psycopg.errors.InsufficientPrivilege:
            continue
        raise AssertionError(f"app_readonly read {table}")
