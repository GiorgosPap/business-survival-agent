import pytest
from pydantic import ValidationError

from contracts import (
    TOOLS,
    GetBusynessResult,
    GetNeighbourhoodResult,
    ResolveLocationResult,
    ScoreOpeningsResult,
)
from fakes import busyness_result, neighbourhood_result, resolve_location_result, score_openings_result
from harness import Config


def test_every_tool_the_agent_can_call_is_routed_to_a_server():
    routing = Config().routing

    assert set(routing) == set(TOOLS)
    assert routing["get_neighbourhood"] == "chicago-data-mcp"
    assert routing["get_busyness"] == "places-mcp"


def test_neighbourhood_features_carry_the_model_feature_names_per_ring():
    result = GetNeighbourhoodResult.model_validate(neighbourhood_result())

    names = set(result.features.model_dump())
    assert len(names) == 15
    assert {"density_150", "competition_400", "churn_800", "past_survival_150", "neighbour_age_800"} <= names


def test_past_survival_is_blank_with_fewer_than_five_past_openings():
    body = neighbourhood_result()
    body["features"]["past_survival_150"] = None

    assert GetNeighbourhoodResult.model_validate(body).features.past_survival_150 is None


def test_at_most_ten_same_category_neighbours_come_back():
    body = neighbourhood_result()
    body["same_category_neighbours"] = body["same_category_neighbours"] * 11

    with pytest.raises(ValidationError):
        GetNeighbourhoodResult.model_validate(body)


def test_a_masked_tract_marks_its_rideshare_figure_as_a_community_area_fallback():
    body = busyness_result(masked=True)

    rideshare = GetBusynessResult.model_validate(body).rideshare
    assert rideshare.fallback == "community_area"


def test_rideshare_fallback_accepts_only_community_area():
    body = busyness_result()
    body["rideshare"]["fallback"] = "city"

    with pytest.raises(ValidationError):
        GetBusynessResult.model_validate(body)


@pytest.mark.parametrize(
    ("model", "body"),
    [
        (GetNeighbourhoodResult, neighbourhood_result()),
        (GetBusynessResult, busyness_result()),
        (ScoreOpeningsResult, score_openings_result()),
        (ResolveLocationResult, resolve_location_result()),
    ],
)
def test_the_ui_part_of_a_result_parses_as_its_typed_model(model, body):
    assert model.model_validate(body).ui is not None


def test_a_resolved_location_ui_holds_only_the_exact_pin():
    assert resolve_location_result()["ui"] == {"lat": 41.9, "lng": -87.67}


def test_a_neighbourhood_ui_holds_pins_for_neighbours_and_recent_exits():
    ui = GetNeighbourhoodResult.model_validate(neighbourhood_result()).ui

    assert {"lat", "lng", "name", "status_on_as_of"} <= set(ui.same_category_neighbours[0].model_dump())
    assert {"lat", "lng", "name"} <= set(ui.recent_exits[0].model_dump())


def test_a_busyness_ui_holds_a_pin_per_station_and_dock_used():
    ui = GetBusynessResult.model_validate(busyness_result()).ui

    assert {"lat", "lng", "name"} <= set(ui.cta_stations[0].model_dump())
    assert {"lat", "lng", "name"} <= set(ui.divvy_docks[0].model_dump())

