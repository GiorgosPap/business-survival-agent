from datetime import date

from contracts import QueryContext

AS_OF = date(2025, 6, 30)


def qc() -> QueryContext:
    return QueryContext(as_of=AS_OF, run_id="r1")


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


async def test_an_unrecognised_area_lists_the_3_closest_official_names(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call(
        "chicago-data-mcp", "resolve_area", {"name_or_number": "Narnia"}, qc()
    )

    assert not ok
    assert payload["code"] == "AREA_NOT_RECOGNISED"
    names = [n.strip() for n in payload["hint"].split(":")[1].split(",")]
    assert len(names) == 3


async def test_a_call_without_a_query_context_is_rejected(chicago_data_mcp):
    client = chicago_data_mcp._clients["chicago-data-mcp"]
    async with client:
        result = await client.call_tool_mcp("resolve_area", {"name_or_number": "22"}, meta={})

    assert result.is_error
    assert result.structured_content["code"] == "INVALID_ARGUMENT"
