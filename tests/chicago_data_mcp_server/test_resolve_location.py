from datetime import date

from contracts import QueryContext

from .conftest import call_without_query_context
from .fake_geocoder import IN_CHICAGO_ADDRESS, OUTSIDE_CHICAGO_ADDRESS

AS_OF = date(2025, 6, 30)


def qc(as_of: date = AS_OF) -> QueryContext:
    return QueryContext(as_of=as_of, run_id="r1")


async def test_an_in_chicago_address_resolves_to_its_h3_tract_and_community_area(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call(
        "chicago-data-mcp", "resolve_location", {"address": IN_CHICAGO_ADDRESS}, qc()
    )

    assert ok
    assert payload["location"] == "8f2664ca1c98342"
    assert payload["tract_2010"] == "17031211700"
    assert payload["community_area"] == {"id": 22, "name": "Logan Square"}
    assert payload["matched_address"] == "2200 N MILWAUKEE AVE, CHICAGO, IL, 60647"


async def test_the_lat_lng_pin_goes_only_in_ui(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call(
        "chicago-data-mcp", "resolve_location", {"address": IN_CHICAGO_ADDRESS}, qc()
    )

    assert ok
    assert payload["ui"] == {"lat": 41.9289, "lng": -87.7076}
    assert "lat" not in payload and "lng" not in payload


async def test_an_outside_chicago_address_is_rejected(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call(
        "chicago-data-mcp", "resolve_location", {"address": OUTSIDE_CHICAGO_ADDRESS}, qc()
    )

    assert not ok
    assert payload["code"] == "OUTSIDE_CHICAGO"


async def test_an_unmatched_address_is_rejected_with_a_hint(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call(
        "chicago-data-mcp", "resolve_location", {"address": "nonsense address nowhere"}, qc()
    )

    assert not ok
    assert payload["code"] == "ADDRESS_NOT_FOUND"
    assert payload["hint"]


async def test_a_call_without_a_query_context_is_rejected(chicago_data_mcp):
    result = await call_without_query_context(chicago_data_mcp, "resolve_location", {"address": IN_CHICAGO_ADDRESS})

    assert result.is_error
    assert result.structured_content["code"] == "INVALID_ARGUMENT"


async def test_an_as_of_after_the_latest_loaded_data_date_is_still_accepted(chicago_data_mcp):
    # resolve_location ignores as_of (#28 Implementation Decisions), so there's nothing to check it against.
    ok, payload = await chicago_data_mcp.call(
        "chicago-data-mcp", "resolve_location", {"address": IN_CHICAGO_ADDRESS}, qc(as_of=date(2099, 1, 1))
    )

    assert ok
    assert payload["community_area"] == {"id": 22, "name": "Logan Square"}
