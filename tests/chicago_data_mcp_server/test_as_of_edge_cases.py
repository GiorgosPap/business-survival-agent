"""The 5 as-of edge cases of the fixture dataset (#28 Testing Decisions), read as the read-only role.

The `stub_*_as_of` functions stand in for the real ones that #32's tickets own; delete each test
here once the tool that owns its edge case tests it through the MCP server.
"""

from datetime import date

import psycopg
import pytest

AS_OF = date(2025, 6, 30)


def _outcome(readonly_conn, business_id: str, as_of: date) -> str | None:
    [row] = readonly_conn.execute(
        "SELECT stub_opening_outcome_as_of(%s, %s) AS outcome", (business_id, as_of)
    ).fetchall()
    return row["outcome"]


def _lookalike_pool(readonly_conn, category: str, as_of: date) -> dict[str, str]:
    rows = readonly_conn.execute("SELECT * FROM stub_lookalike_pool_as_of(%s, %s)", (category, as_of)).fetchall()
    return {row["business_id"]: row["outcome"] for row in rows}


def _rideshare(readonly_conn, tract: str, as_of: date) -> list[dict]:
    return readonly_conn.execute("SELECT * FROM stub_rideshare_as_of(%s, %s)", (tract, as_of)).fetchall()


def test_a_licence_recorded_after_as_of_is_invisible(readonly_conn):
    assert _outcome(readonly_conn, "biz-humboldt-bakery", AS_OF) is None
    assert "biz-humboldt-bakery" not in _lookalike_pool(readonly_conn, "restaurants", AS_OF)


def test_a_backdated_renewal_recorded_after_as_of_still_reads_not_renewed(readonly_conn):
    assert _outcome(readonly_conn, "biz-wicker-tacos", AS_OF) == "not_renewed"
    assert _outcome(readonly_conn, "biz-wicker-tacos", date(2025, 8, 2)) == "survival"


@pytest.mark.parametrize("business_id", ["biz-kedzie-noodles", "biz-fullerton-pizza"], ids=["unrenewed", "renewed"])
def test_an_opening_whose_12_month_wait_has_not_ended_is_not_a_lookalike(readonly_conn, business_id):
    assert _outcome(readonly_conn, business_id, AS_OF) == "wait_not_ended"
    assert business_id not in _lookalike_pool(readonly_conn, "restaurants", AS_OF)


@pytest.mark.parametrize("business_id", ["biz-armitage-grill", "biz-damen-deli"], ids=["renewed", "unrenewed"])
def test_a_c_loc_relocation_is_neither_a_survival_nor_a_closure(readonly_conn, business_id):
    assert _outcome(readonly_conn, business_id, AS_OF) == "relocation"
    assert business_id not in _lookalike_pool(readonly_conn, "restaurants", AS_OF)


def test_a_c_loc_recorded_after_the_first_term_does_not_undo_a_survival(readonly_conn):
    assert _outcome(readonly_conn, "biz-logan-diner", AS_OF) == "survival"


def test_the_lookalike_pool_holds_only_openings_with_a_known_outcome(readonly_conn):
    assert _lookalike_pool(readonly_conn, "restaurants", AS_OF) == {
        "biz-logan-diner": "survival",
        "biz-wicker-tacos": "not_renewed",
    }


def test_an_unmasked_tract_reports_its_own_rideshare_figure(readonly_conn):
    assert _rideshare(readonly_conn, "17031211700", AS_OF) == [{"trips_per_km2_month": 120.5, "fallback": None}]


def test_a_masked_tract_falls_back_to_its_community_area(readonly_conn):
    assert _rideshare(readonly_conn, "17031230100", AS_OF) == [
        {"trips_per_km2_month": 80.0, "fallback": "community_area"}
    ]


@pytest.mark.parametrize("table", ["stub_licence_terms", "stub_rideshare_tract", "stub_rideshare_community_area"])
def test_the_read_only_role_cannot_read_the_stub_tables(readonly_conn, table):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        readonly_conn.execute(f"SELECT * FROM {table}")
