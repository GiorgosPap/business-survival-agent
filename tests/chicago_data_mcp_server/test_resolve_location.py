from datetime import date

import pytest

from contracts import QueryContext

from .conftest import LATEST_DATA_DATE, qc
from .fake_geocoder import (
    AMBIGUOUS_ADDRESS,
    IN_CHICAGO_ADDRESS,
    NO_CITY_ADDRESS,
    NO_MATCH_ADDRESS,
    OUTSIDE_CHICAGO_ADDRESS,
    SAME_ADDRESS_TWICE,
)


async def test_an_in_chicago_address_resolves_to_its_h3_tract_and_community_area(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call("resolve_location", {"address": IN_CHICAGO_ADDRESS}, qc())

    assert ok
    assert payload["location"] == "8f2664ca106ad82"
    assert payload["tract_2010"] == "17031221400"
    assert payload["community_area"] == {"id": 22, "name": "Logan Square"}
    assert payload["matched_address"] == "2200 N MILWAUKEE AVE, CHICAGO, IL, 60647"


async def test_the_lat_lng_pin_goes_only_in_ui(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call("resolve_location", {"address": IN_CHICAGO_ADDRESS}, qc())

    assert ok
    assert payload["ui"] == {"lat": 41.920765017166, "lng": -87.693981402688}
    assert set(payload) == {"location", "matched_address", "tract_2010", "community_area", "ui"}


async def test_an_outside_chicago_address_is_rejected(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call("resolve_location", {"address": OUTSIDE_CHICAGO_ADDRESS}, qc())

    assert not ok
    assert payload["code"] == "OUTSIDE_CHICAGO"


async def test_an_unmatched_address_is_rejected_with_a_hint(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call("resolve_location", {"address": NO_MATCH_ADDRESS}, qc())

    assert not ok
    assert payload["code"] == "ADDRESS_NOT_FOUND"
    assert payload["hint"]


async def test_an_address_without_a_city_is_rejected_with_a_hint_to_add_one(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call("resolve_location", {"address": NO_CITY_ADDRESS}, qc())

    assert not ok
    assert payload["code"] == "ADDRESS_NOT_FOUND"
    assert "city" in payload["hint"]


async def test_an_address_with_several_matches_is_ambiguous_and_lists_them(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call("resolve_location", {"address": AMBIGUOUS_ADDRESS}, qc())

    assert not ok
    assert payload["code"] == "AMBIGUOUS_MATCH"
    assert payload["candidates"] == [
        {"matched_address": "1200 S WESTERN AVE, CHICAGO, IL, 60608"},
        {"matched_address": "1200 N WESTERN AVE, CHICAGO, IL, 60622"},
    ]


async def test_the_first_of_two_matches_with_the_same_address_wins(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call("resolve_location", {"address": SAME_ADDRESS_TWICE}, qc())

    assert ok
    assert payload["location"] == "8f2664ca106ad82"


@pytest.mark.parametrize("address", ["", "   ", "1" * 101])
async def test_an_empty_or_over_long_address_is_an_invalid_argument(chicago_data_mcp, address):
    ok, payload = await chicago_data_mcp.call("resolve_location", {"address": address}, qc())

    assert not ok
    assert payload["code"] == "INVALID_ARGUMENT"
    assert [problem["field"] for problem in payload["fields"]] == ["address"]


async def test_a_call_without_a_query_context_is_rejected(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call("resolve_location", {"address": IN_CHICAGO_ADDRESS}, None)

    assert not ok
    assert payload["code"] == "INVALID_ARGUMENT"


async def test_a_call_with_a_malformed_query_context_is_rejected(chicago_data_mcp):
    no_run_id = QueryContext.model_construct(as_of=LATEST_DATA_DATE)

    ok, payload = await chicago_data_mcp.call("resolve_location", {"address": IN_CHICAGO_ADDRESS}, no_run_id)

    assert not ok
    assert payload["code"] == "INVALID_ARGUMENT"


async def test_an_as_of_after_the_latest_loaded_data_date_is_rejected(chicago_data_mcp):
    # resolve_location ignores as_of, but one QueryContext is valid for every tool or for none (#28).
    ok, payload = await chicago_data_mcp.call(
        "resolve_location", {"address": IN_CHICAGO_ADDRESS}, qc(as_of=date(2099, 1, 1))
    )

    assert not ok
    assert payload["code"] == "INVALID_ARGUMENT"


async def test_an_as_of_on_the_latest_loaded_data_date_is_accepted(chicago_data_mcp):
    ok, _ = await chicago_data_mcp.call("resolve_location", {"address": IN_CHICAGO_ADDRESS}, qc(as_of=LATEST_DATA_DATE))

    assert ok


async def test_the_user_text_never_appears_in_an_error(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call("resolve_location", {"address": NO_MATCH_ADDRESS}, qc())

    assert not ok
    assert NO_MATCH_ADDRESS not in str(payload)
