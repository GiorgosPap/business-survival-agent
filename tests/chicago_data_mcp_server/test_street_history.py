from datetime import date

import pytest

from contracts import QueryContext

from .conftest import EARLY_AS_OF, qc

DIVISION = {"street": "West Division Street", "from_number": 1900, "to_number": 1999}


def _by_year(payload: dict) -> dict[int, tuple[int, int, int]]:
    return {y["year"]: (y["openings"], y["exits"], y["lapses"]) for y in payload["by_year"]}


async def test_openings_and_exits_are_counted_per_year_and_in_total(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call("street_history", DIVISION, qc())

    assert ok
    assert _by_year(payload) == {2021: (2, 0, 0), 2022: (1, 0, 0), 2023: (2, 0, 0), 2024: (0, 2, 0), 2025: (0, 1, 0)}
    assert payload["totals"] == {"openings": 5, "exits": 3, "lapses": 0}


async def test_active_counts_a_returned_business_and_one_inside_the_late_renewal_wait(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call("street_history", DIVISION, qc())

    assert ok
    assert payload["active_on_as_of"] == 2


async def test_a_gap_of_over_a_year_is_a_lapse_and_not_an_exit(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call("street_history", {**DIVISION, "years": 6}, qc())

    assert ok
    assert _by_year(payload)[2020] == (0, 0, 1)


async def test_recent_exits_come_newest_first_without_a_name_and_worded_as_of_the_date(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call("street_history", DIVISION, qc())

    assert ok
    assert [e["business_id"] for e in payload["recent_exits"]] == ["501-1", "502-1", "505-1"]
    assert {e["status"] for e in payload["recent_exits"]} == {"not renewed (as of this date)"}
    assert not any(name in str(payload) for name in ("Quill", "Ember", "Zephyr", "LLC"))


async def test_recent_exits_stop_at_20(chicago_data_mcp):
    augusta = {"street": "W Augusta Blvd", "from_number": 2000, "to_number": 2099}

    ok, payload = await chicago_data_mcp.call("street_history", augusta, qc())

    assert ok
    assert payload["totals"]["exits"] == 21
    assert len(payload["recent_exits"]) == 20


async def test_a_business_that_relocated_is_not_counted_as_open_on_the_street(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call("street_history", DIVISION, qc(as_of=date(2023, 2, 1)))

    assert ok
    assert payload["active_on_as_of"] == 4


async def test_a_backdated_renewal_undoes_the_exit_only_from_the_day_after_it_was_recorded(chicago_data_mcp):
    _, on_the_day = await chicago_data_mcp.call("street_history", DIVISION, qc(as_of=date(2025, 8, 1)))
    _, day_after = await chicago_data_mcp.call("street_history", DIVISION, qc(as_of=date(2025, 8, 2)))

    assert "501-1" in [e["business_id"] for e in on_the_day["recent_exits"]]
    assert "501-1" not in [e["business_id"] for e in day_after["recent_exits"]]
    assert day_after["active_on_as_of"] == on_the_day["active_on_as_of"] + 1


async def test_a_category_narrows_every_count(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call("street_history", {**DIVISION, "category": "cafes"}, qc())

    assert ok
    assert payload["totals"] == {"openings": 2, "exits": 2, "lapses": 0}
    assert payload["active_on_as_of"] == 0


async def test_an_excluded_business_is_left_out(chicago_data_mcp):
    query = QueryContext(as_of=EARLY_AS_OF, run_id="r1", exclude_business_ids=["502-1"])

    ok, payload = await chicago_data_mcp.call("street_history", DIVISION, query)

    assert ok
    assert payload["totals"] == {"openings": 4, "exits": 2, "lapses": 0}


async def test_a_street_without_its_direction_is_ambiguous_when_both_halves_have_the_numbers(chicago_data_mcp):
    ok, payload = await chicago_data_mcp.call("street_history", {**DIVISION, "street": "Division"}, qc())

    assert not ok
    assert payload["code"] == "AMBIGUOUS_MATCH"
    assert payload["candidates"] == [{"direction": "E"}, {"direction": "W"}]


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"street": "W Nowhere Ave"}, "NO_MATCH"),
        ({"category": "banks"}, "UNSUPPORTED_CATEGORY"),
        ({"years": 11}, "INVALID_ARGUMENT"),
        ({"years": 0}, "INVALID_ARGUMENT"),
        ({"street": " "}, "INVALID_ARGUMENT"),
    ],
)
async def test_what_cannot_be_counted_is_an_error(chicago_data_mcp, change, code):
    ok, payload = await chicago_data_mcp.call("street_history", {**DIVISION, **change}, qc())

    assert not ok
    assert payload["code"] == code
