from datetime import date

from .conftest import call_without_query_context, qc


async def test_a_loose_name_resolves_to_the_official_id_and_name(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call(
        "chicago-data-mcp", "resolve_area", {"name_or_number": "logan sq"}, qc()
    )

    assert ok
    assert payload == {"id": 22, "name": "Logan Square"}


async def test_a_number_resolves_to_its_official_name(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call("chicago-data-mcp", "resolve_area", {"name_or_number": "22"}, qc())

    assert ok
    assert payload == {"id": 22, "name": "Logan Square"}


async def test_an_unrecognised_area_lists_the_3_closest_official_areas_as_candidates(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call(
        "chicago-data-mcp", "resolve_area", {"name_or_number": "Narnia"}, qc()
    )

    assert not ok
    assert payload["code"] == "AREA_NOT_RECOGNISED"
    assert len(payload["candidates"]) == 3
    assert all(set(c) == {"id", "name"} for c in payload["candidates"])
    assert "Narnia" not in payload["message"] + payload["hint"]


async def test_a_call_without_a_query_context_is_rejected(chicago_data_mcp):
    result = await call_without_query_context(chicago_data_mcp, "resolve_area", {"name_or_number": "22"})

    assert result.is_error
    assert result.structured_content["code"] == "INVALID_ARGUMENT"


async def test_an_as_of_after_the_latest_loaded_data_date_is_rejected(chicago_data_mcp):
    # resolve_area ignores as_of, but one QueryContext is valid for every tool or for none (#28).
    ok, payload = await chicago_data_mcp.call(
        "chicago-data-mcp", "resolve_area", {"name_or_number": "22"}, qc(as_of=date(2099, 1, 1))
    )

    assert not ok
    assert payload["code"] == "INVALID_ARGUMENT"
    # The LLM never sees the QueryContext (ADR 0003), so neither date may leak into the error.
    assert "2099" not in str(payload) and "2026" not in str(payload)


async def test_a_missing_argument_is_rejected_as_invalid_argument(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call("chicago-data-mcp", "resolve_area", {}, qc())

    assert not ok
    assert payload["code"] == "INVALID_ARGUMENT"
    assert [f["field"] for f in payload["fields"]] == ["name_or_number"]
    assert payload["hint"]
