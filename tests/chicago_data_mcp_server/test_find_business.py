from datetime import date

from contracts import QueryContext

EARLY_AS_OF = date(2025, 6, 30)
LATE_AS_OF = date(2026, 1, 1)


def qc(as_of: date = EARLY_AS_OF) -> QueryContext:
    return QueryContext(as_of=as_of, run_id="r1")


async def test_an_unambiguous_name_resolves_to_an_id_and_a_location(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call(
        "chicago-data-mcp", "find_business", {"name_query": "Joe's Phones"}, qc()
    )

    assert ok
    assert payload["business_id"] == "biz-joes-phones"
    assert payload["category"] == "phones"
    assert payload["location"] == "8f2664ca1c98342"
    assert payload["status_on_as_of"] == "active"


async def test_names_never_appear_in_the_result(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call(
        "chicago-data-mcp", "find_business", {"name_query": "Joe's Phones"}, qc()
    )

    assert ok
    assert "legal_name" not in payload and "trading_name" not in payload
    assert "Joe" not in str(payload)


async def test_several_fits_come_back_as_ambiguous_with_candidates(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call(
        "chicago-data-mcp", "find_business", {"name_query": "Starbrew Coffee"}, qc()
    )

    assert not ok
    assert payload["code"] == "AMBIGUOUS_MATCH"
    assert len(payload["candidates"]) == 2
    ids = {c["business_id"] for c in payload["candidates"]}
    assert ids == {"biz-starbrew-1", "biz-starbrew-2"}
    assert all("legal_name" not in c and "trading_name" not in c for c in payload["candidates"])


async def test_a_community_area_filter_can_turn_an_ambiguous_match_unambiguous(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call(
        "chicago-data-mcp",
        "find_business",
        {"name_query": "Bright Light Cafe", "community_area": 6},
        qc(),
    )

    assert ok
    assert payload["business_id"] == "biz-bright-light-cafe"


async def test_no_fit_is_rejected_with_a_hint(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call(
        "chicago-data-mcp", "find_business", {"name_query": "Zzyzx Nonexistent Business"}, qc()
    )

    assert not ok
    assert payload["code"] == "NO_MATCH"
    assert payload["hint"]


async def test_a_business_recorded_after_as_of_is_invisible(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call(
        "chicago-data-mcp", "find_business", {"name_query": "Future Cafe"}, qc()
    )

    assert not ok
    assert payload["code"] == "NO_MATCH"


async def test_a_business_visible_once_as_of_passes_its_recording_date(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call(
        "chicago-data-mcp", "find_business", {"name_query": "Future Cafe"}, qc(as_of=date(2026, 1, 1))
    )

    assert ok
    assert payload["business_id"] == "biz-future-cafe"


async def test_a_backdated_ending_recorded_after_as_of_still_reads_active(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call(
        "chicago-data-mcp", "find_business", {"name_query": "Logan Diner"}, qc()
    )

    assert ok
    assert payload["status_on_as_of"] == "active"


async def test_the_ending_appears_once_as_of_passes_its_recording_date(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call(
        "chicago-data-mcp", "find_business", {"name_query": "Logan Diner"}, qc(as_of=LATE_AS_OF)
    )

    assert ok
    assert payload["status_on_as_of"] == "ended"


async def test_a_call_without_a_query_context_is_rejected(chicago_data_mcp):
    client = chicago_data_mcp._clients["chicago-data-mcp"]
    async with client:
        result = await client.call_tool_mcp("find_business", {"name_query": "Joe's Phones"}, meta={})

    assert result.is_error
    assert result.structured_content["code"] == "INVALID_ARGUMENT"
