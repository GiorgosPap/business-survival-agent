from datetime import date

from .conftest import LATEST_DATA_DATE, call_without_query_context, qc
from .fake_geocoder import IN_CHICAGO_ADDRESS, OUTSIDE_CHICAGO_ADDRESS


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
    assert set(payload) == {"location", "matched_address", "tract_2010", "community_area", "ui"}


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


async def test_an_as_of_after_the_latest_loaded_data_date_is_rejected(chicago_data_mcp):
    # resolve_location ignores as_of, but one QueryContext is valid for every tool or for none (#28).
    ok, payload = await chicago_data_mcp.call(
        "chicago-data-mcp", "resolve_location", {"address": IN_CHICAGO_ADDRESS}, qc(as_of=date(2099, 1, 1))
    )

    assert not ok
    assert payload["code"] == "INVALID_ARGUMENT"


async def test_an_as_of_on_the_latest_loaded_data_date_is_accepted(chicago_data_mcp):
    ok, _ = await chicago_data_mcp.call(
        "chicago-data-mcp", "resolve_location", {"address": IN_CHICAGO_ADDRESS}, qc(as_of=LATEST_DATA_DATE)
    )

    assert ok


async def test_the_user_text_never_appears_in_an_error(chicago_data_mcp):
    address = "nonsense address nowhere"
    ok, payload = await chicago_data_mcp.call("chicago-data-mcp", "resolve_location", {"address": address}, qc())

    assert not ok
    assert address not in str(payload)

