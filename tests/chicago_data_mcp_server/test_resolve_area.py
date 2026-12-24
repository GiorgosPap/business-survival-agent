from datetime import date

import pytest

from .conftest import qc


async def test_a_loose_name_resolves_to_the_official_id_and_name(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call("resolve_area", {"name_or_number": "logan sq"}, qc())

    assert ok
    assert payload == {"id": 22, "name": "Logan Square"}


async def test_a_number_resolves_to_its_official_name(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call("resolve_area", {"name_or_number": "22"}, qc())

    assert ok
    assert payload == {"id": 22, "name": "Logan Square"}


async def test_an_exact_name_wins_over_a_longer_one_that_contains_it(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call("resolve_area", {"name_or_number": "englewood"}, qc())

    assert ok
    assert payload == {"id": 68, "name": "Englewood"}


@pytest.mark.parametrize(
    ("short_form", "area"),
    [
        ("w englewood", {"id": 67, "name": "West Englewood"}),
        ("W. Pullman", {"id": 53, "name": "West Pullman"}),
        ("n lawndale", {"id": 29, "name": "North Lawndale"}),
        ("s lawndale", {"id": 30, "name": "South Lawndale"}),
        ("e garfield park", {"id": 27, "name": "East Garfield Park"}),
        ("w garfield park", {"id": 26, "name": "West Garfield Park"}),
        ("s chicago", {"id": 46, "name": "South Chicago"}),
        ("N.Park", {"id": 13, "name": "North Park"}),
    ],
)
async def test_a_leading_direction_letter_stands_for_the_whole_word(chicago_data_mcp, short_form, area):
    ok, payload = await chicago_data_mcp.call("resolve_area", {"name_or_number": short_form}, qc())

    assert ok
    assert payload == area


async def test_spaces_around_a_number_are_ignored(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call("resolve_area", {"name_or_number": " 22 "}, qc())

    assert ok
    assert payload == {"id": 22, "name": "Logan Square"}


async def test_an_unrecognised_area_lists_the_3_closest_official_areas_as_candidates(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call("resolve_area", {"name_or_number": "downtown"}, qc())

    assert not ok
    assert payload["code"] == "AREA_NOT_RECOGNISED"
    assert payload["candidates"] == [
        {"id": 3, "name": "Uptown"},
        {"id": 24, "name": "West Town"},
        {"id": 35, "name": "Douglas"},
    ]
    assert "downtown" not in payload["message"] + payload["hint"]


@pytest.mark.parametrize("number", ["0", "78", "99999999999"])
async def test_a_number_outside_1_to_77_is_not_recognised(chicago_data_mcp, number):
    ok, payload = await chicago_data_mcp.call("resolve_area", {"name_or_number": number}, qc())

    assert not ok
    assert payload["code"] == "AREA_NOT_RECOGNISED"
    assert len(payload["candidates"]) == 3


async def test_a_name_that_fits_several_areas_is_ambiguous_and_lists_them(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call("resolve_area", {"name_or_number": "Garfield Park"}, qc())

    assert not ok
    assert payload["code"] == "AMBIGUOUS_MATCH"
    assert payload["candidates"] == [
        {"id": 26, "name": "West Garfield Park"},
        {"id": 27, "name": "East Garfield Park"},
    ]


async def test_a_weak_match_with_others_close_behind_is_not_taken_as_the_answer(chicago_data_mcp):
    # Wicker Park is no official Community Area; Fuller Park is only the nearest spelling.
    ok, payload = await chicago_data_mcp.call("resolve_area", {"name_or_number": "Wicker Park"}, qc())

    assert not ok
    assert payload["code"] == "AMBIGUOUS_MATCH"


@pytest.mark.parametrize("name_or_number", ["", "   "])
async def test_an_empty_argument_is_an_invalid_argument(chicago_data_mcp, name_or_number):
    ok, payload = await chicago_data_mcp.call("resolve_area", {"name_or_number": name_or_number}, qc())

    assert not ok
    assert payload["code"] == "INVALID_ARGUMENT"
    assert [problem["field"] for problem in payload["fields"]] == ["name_or_number"]


async def test_a_call_without_a_query_context_is_rejected(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call("resolve_area", {"name_or_number": "22"}, None)

    assert not ok
    assert payload["code"] == "INVALID_ARGUMENT"


async def test_an_as_of_after_the_latest_loaded_data_date_is_rejected(chicago_data_mcp):
    # resolve_area ignores as_of, but one QueryContext is valid for every tool or for none (#28).
    ok, payload = await chicago_data_mcp.call("resolve_area", {"name_or_number": "22"}, qc(as_of=date(2099, 1, 1)))

    assert not ok
    assert payload["code"] == "INVALID_ARGUMENT"
    # The LLM never sees the QueryContext (ADR 0003), so neither date may leak into the error.
    assert "2099" not in str(payload) and "2026" not in str(payload)


async def test_a_missing_argument_is_rejected_as_invalid_argument(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call("resolve_area", {}, qc())

    assert not ok
    assert payload["code"] == "INVALID_ARGUMENT"
    assert [f["field"] for f in payload["fields"]] == ["name_or_number"]
    assert payload["hint"]
