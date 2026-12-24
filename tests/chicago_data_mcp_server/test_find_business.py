from datetime import date

import pytest

from contracts import QueryContext

from .conftest import LATEST_DATA_DATE, qc


async def test_an_unambiguous_name_resolves_to_an_id_and_a_location(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call("find_business", {"name_query": "Joe's Phones"}, qc())

    assert ok
    assert payload["business_id"] == "biz-joes-phones"
    assert payload["category"] == "phones"
    assert payload["location"] == "8f2664ca106ad82"
    assert payload["status_on_as_of"] == "active"


async def test_names_never_appear_in_the_result(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call("find_business", {"name_query": "Joe's Phones"}, qc())

    assert ok
    llm_part = {k: v for k, v in payload.items() if k != "ui"}
    assert set(llm_part) == {"business_id", "category", "address", "location", "status_on_as_of"}


async def test_no_name_of_any_business_appears_outside_ui(chicago_data_mcp, conn):
    names = conn.execute("SELECT DISTINCT trading_name, legal_name FROM businesses").fetchall()
    known = {name.lower() for row in names for name in row.values()}
    codes = set()

    for trading_name in sorted({row["trading_name"] for row in names}):
        ok, payload = await chicago_data_mcp.call(
            "find_business", {"name_query": trading_name}, qc(as_of=LATEST_DATA_DATE)
        )
        codes.add("ok" if ok else payload["code"])
        seen_by_llm = str({k: v for k, v in payload.items() if k != "ui"}).lower()
        assert [name for name in known if name in seen_by_llm] == []

    assert codes == {"ok", "AMBIGUOUS_MATCH"}


async def test_the_trading_name_goes_only_in_ui(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call("find_business", {"name_query": "Joe's Phones"}, qc())

    assert ok
    assert payload["ui"] == {"name": "Joe's Phones"}


async def test_several_fits_come_back_as_ambiguous_with_candidates(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call("find_business", {"name_query": "Starbrew Coffee"}, qc())

    assert not ok
    assert payload["code"] == "AMBIGUOUS_MATCH"
    assert len(payload["candidates"]) == 2
    ids = {c["business_id"] for c in payload["candidates"]}
    assert ids == {"biz-starbrew-1", "biz-starbrew-2"}
    assert all("legal_name" not in c and "trading_name" not in c for c in payload["candidates"])


async def test_a_community_area_filter_can_turn_an_ambiguous_match_unambiguous(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call(
        "find_business",
        {"name_query": "Bright Light Cafe", "community_area": 6},
        qc(),
    )

    assert ok
    assert payload["business_id"] == "biz-bright-light-cafe"


async def test_no_fit_is_rejected_with_a_hint(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call("find_business", {"name_query": "Zzyzx Nonexistent Business"}, qc())

    assert not ok
    assert payload["code"] == "NO_MATCH"
    assert payload["hint"]


async def test_the_newest_recording_is_invisible_on_its_date_and_visible_on_the_latest_data_date(chicago_data_mcp):
    # Only facts recorded before as_of count (ADR 0001), so the latest data date is the day after the newest recording.
    on_its_date, _ = await chicago_data_mcp.call(
        "find_business", {"name_query": "Future Cafe"}, qc(as_of=date(2026, 1, 1))
    )
    on_latest, payload = await chicago_data_mcp.call(
        "find_business", {"name_query": "Future Cafe"}, qc(as_of=LATEST_DATA_DATE)
    )

    assert not on_its_date
    assert on_latest
    assert payload["business_id"] == "biz-future-cafe"


async def test_a_business_in_no_walk_in_category_is_still_found(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call("find_business", {"name_query": "Lakeview Savings Bank"}, qc())

    assert ok
    assert payload["business_id"] == "biz-lakeview-bank"
    assert payload["category"] == "banks"


async def test_a_business_becomes_visible_the_day_after_its_recording_date(chicago_data_mcp):
    on_the_day, _ = await chicago_data_mcp.call(
        "find_business", {"name_query": "Humboldt Bakery"}, qc(as_of=date(2025, 7, 1))
    )
    day_after, payload = await chicago_data_mcp.call(
        "find_business", {"name_query": "Humboldt Bakery"}, qc(as_of=date(2025, 7, 2))
    )

    assert not on_the_day
    assert day_after
    assert payload["business_id"] == "biz-humboldt-bakery"


async def test_an_ending_recorded_after_as_of_still_reads_active(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call("find_business", {"name_query": "Logan Diner"}, qc())

    assert ok
    assert payload["status_on_as_of"] == "active"


async def test_an_ending_recorded_on_the_as_of_date_still_reads_active(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call(
        "find_business", {"name_query": "Logan Diner"}, qc(as_of=date(2025, 12, 1))
    )

    assert ok
    assert payload["status_on_as_of"] == "active"


async def test_the_ending_appears_the_day_after_its_recording_date(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call(
        "find_business", {"name_query": "Logan Diner"}, qc(as_of=date(2025, 12, 2))
    )

    assert ok
    assert payload["status_on_as_of"] == "ended"


async def test_a_call_without_a_query_context_is_rejected(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call("find_business", {"name_query": "Joe's Phones"}, None)

    assert not ok
    assert payload["code"] == "INVALID_ARGUMENT"


async def test_a_community_area_outside_1_to_77_is_rejected_as_invalid_argument(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call(
        "find_business", {"name_query": "Joe's Phones", "community_area": 78}, qc()
    )

    assert not ok
    assert payload["code"] == "INVALID_ARGUMENT"
    assert [f["field"] for f in payload["fields"]] == ["community_area"]
    assert "78" not in str(payload)


@pytest.mark.parametrize("name_query", ["", "   "])
async def test_a_blank_name_is_rejected_as_invalid_argument(chicago_data_mcp, name_query):
    ok, payload = await chicago_data_mcp.call("find_business", {"name_query": name_query}, qc())

    assert not ok
    assert payload["code"] == "INVALID_ARGUMENT"
    assert [f["field"] for f in payload["fields"]] == ["name_query"]


async def test_the_name_query_never_appears_in_an_error(chicago_data_mcp):
    for name_query in ("Zzyzx Nonexistent Business", "Starbrew Coffee"):
        ok, payload = await chicago_data_mcp.call("find_business", {"name_query": name_query}, qc())

        assert not ok
        assert name_query not in payload["message"] + payload["hint"]


async def test_a_large_chain_gives_5_candidates_with_the_active_site_first(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call("find_business", {"name_query": "Nimbus Bagels"}, qc())

    assert not ok
    assert payload["code"] == "AMBIGUOUS_MATCH"
    assert [(c["business_id"], c["status_on_as_of"]) for c in payload["candidates"]] == [
        ("702-7", "active"),
        ("702-1", "ended"),
        ("702-2", "ended"),
        ("702-3", "ended"),
        ("702-4", "ended"),
    ]


@pytest.mark.parametrize(
    ("name", "as_of", "status"),
    [
        # Its term ended on 2025-02-28, and the renewal that continues it was recorded on 2025-08-01.
        ("Quill Espresso", date(2025, 6, 30), "ended"),
        ("Quill Espresso", date(2025, 8, 2), "active"),
        # Its term ended on 2025-05-31. For 90 days a late renewal can still come.
        ("Cobalt Nails", date(2025, 8, 29), "active"),
        ("Cobalt Nails", date(2025, 8, 30), "ended"),
        # Revoked on 2024-03-15: no renewal to wait for.
        ("Zephyr Roasters", date(2024, 3, 15), "active"),
        ("Zephyr Roasters", date(2024, 3, 16), "ended"),
        # A Relocation: its licence at the new site starts on 2022-11-01, while the old term still runs.
        ("Velvet Hem", date(2022, 10, 31), "active"),
        ("Velvet Hem", date(2022, 11, 1), "ended"),
        # A backdated Relocation: it starts on 2025-03-01 and is recorded on 2025-05-01.
        ("Juniper Yarns", date(2025, 5, 1), "active"),
        ("Juniper Yarns", date(2025, 5, 2), "ended"),
        # Only a licence with another code relocated.
        ("Marigold Framing", date(2025, 6, 30), "active"),
    ],
)
async def test_the_status_comes_from_the_licences_recorded_before_as_of(chicago_data_mcp, name, as_of, status):
    ok, payload = await chicago_data_mcp.call("find_business", {"name_query": name}, qc(as_of=as_of))

    assert ok
    assert payload["status_on_as_of"] == status


async def test_a_legal_name_finds_the_business_too(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call("find_business", {"name_query": "Joseph Verdi"}, qc())

    assert ok
    assert payload["business_id"] == "biz-joes-phones"


async def test_a_call_with_a_malformed_query_context_is_rejected(chicago_data_mcp):
    no_run_id = QueryContext.model_construct(as_of=LATEST_DATA_DATE)

    ok, payload = await chicago_data_mcp.call("find_business", {"name_query": "Joe's Phones"}, no_run_id)

    assert not ok
    assert payload["code"] == "INVALID_ARGUMENT"
