"""Canned tool results, valid against `contracts`, for stub servers to return."""

from typing import Any

from pydantic import BaseModel

from contracts import (
    GetBusynessResult,
    GetNeighbourhoodResult,
    ResolveLocationResult,
    ScanAreaResult,
    ScoreOpeningsResult,
    StreetHistoryResult,
)

CAFE_SITE = "8f2664c1a4d1a1a"
UI_MARKER = "UI-ONLY Kopi Café, 1200 N Milwaukee Ave"
CELL_A, CELL_B = "89264c1a4d3ffff", "89264c1a4d7ffff"


def _with_ui(model: type[BaseModel], body: dict[str, Any], ui: dict[str, Any]) -> dict[str, Any]:
    """Check the LLM part and the `ui` part against `model`, then join them."""
    model.model_validate({**body, "ui": ui})
    return {**body, "ui": ui}


def scored_planned_opening(
    location: str = CAFE_SITE,
    category: str = "cafes",
    p: float = 0.612,
    interval: tuple[float, float] = (0.55, 0.67),
) -> dict[str, Any]:
    return {
        "location": location,
        "category": category,
        "p": p,
        "interval": list(interval),
        "category_average": {"value": 0.58, "range": [0.52, 0.64]},
        "low_confidence": [],
        "drivers": [
            {"feature": "same_category_150m", "value": 2, "direction": "up"},
            {"feature": "exits_400m", "value": 7, "direction": "down"},
        ],
        "seen_in_training": False,
        "lookalikes": {"results": [], "vote": {"survived": 3, "of": 5, "share": 0.6}},
    }


def score_openings_result(
    *openings: dict[str, Any], too_close_to_call: list[tuple[int, int]] = (), ui: dict | None = None
) -> dict[str, Any]:
    """A full `score_openings` result: the LLM part plus a `ui` part holding UI_MARKER."""
    body = {
        "openings": list(openings) or [scored_planned_opening()],
        "too_close_to_call": [list(pair) for pair in too_close_to_call],
        "model_version": "b2n-test",
        "calibration_year": 2024,
    }
    return _with_ui(
        ScoreOpeningsResult, body, ui if ui is not None else {"sites": [{"lat": 41.9, "lng": -87.67, "name": UI_MARKER}]}
    )


def scan_area_result() -> dict[str, Any]:
    body = {
        "category_average": {"value": 0.58, "range": [0.52, 0.64]},
        "scored": 310,
        "skipped": 12,
        "area_low_confidence": False,
        "highlighted_total": 2,
        "highlighted": [
            {"cell": CELL_A, "p": 0.66, "interval": [0.6, 0.71]},
            {"cell": CELL_B, "p": 0.63, "interval": [0.57, 0.69]},
        ],
    }
    ScanAreaResult.model_validate(body)
    return {**body, "ui": {"grid": [{"cell": CELL_A, "p": 0.66}]}}


def street_history_result() -> dict[str, Any]:
    body = {
        "by_year": [
            {"year": 2023, "openings": 4, "exits": 1, "lapses": 0},
            {"year": 2024, "openings": 2, "exits": 3, "lapses": 1},
        ],
        "active_on_as_of": 17,
        "recent_exits": [],
    }
    StreetHistoryResult.model_validate(body)
    return body


def tool_error(code: str, message: str = "stub error", hint: str | None = None) -> dict[str, Any]:
    return {"code": code, "message": message, "hint": hint}


def resolve_location_result(location: str = CAFE_SITE, ui: dict | None = None) -> dict[str, Any]:
    body = {
        "location": location,
        "matched_address": "1200 N MILWAUKEE AVE",
        "tract_2010": "17031241300",
        "community_area": {"id": 24, "name": "WEST TOWN"},
    }
    return _with_ui(ResolveLocationResult, body, ui if ui is not None else {"lat": 41.9, "lng": -87.67})


def neighbourhood_result() -> dict[str, Any]:
    """A full `get_neighbourhood` result: the LLM part plus a `ui` part holding UI_MARKER."""
    features = {}
    for ring in (150, 400, 800):
        features |= {
            f"density_{ring}": ring // 10,
            f"competition_{ring}": ring // 100,
            f"churn_{ring}": ring // 200,
            f"past_survival_{ring}": 0.62,
            f"neighbour_age_{ring}": 6.4,
        }
    body = {
        "features": features,
        "same_category_neighbours": [
            {"business_id": "2741995", "distance_m": 85.0, "status_on_as_of": "active", "opening_month": "2019-04"},
            {"business_id": "2800113", "distance_m": 140.0, "status_on_as_of": "ended", "opening_month": "2021-11"},
        ],
    }
    return _with_ui(
        GetNeighbourhoodResult,
        body,
        {
            "same_category_neighbours": [
                {"business_id": "2741995", "lat": 41.9, "lng": -87.67, "name": UI_MARKER, "status_on_as_of": "active"},
            ],
            "recent_exits": [{"lat": 41.901, "lng": -87.671, "name": UI_MARKER}],
        },
    )


def busyness_result(masked: bool = False) -> dict[str, Any]:
    """A full `get_busyness` result: the LLM part plus a `ui` part holding UI_MARKER."""
    body = {
        "window": {"from_month": "2024-01", "to_month": "2024-12"},
        "rideshare": {
            "dropoffs_per_km2_per_month": 1830.5,
            "city_relative": 1.42,
            "fallback": "community_area" if masked else None,
        },
        "cta": {"stations": 2, "daily_entries": 5120.0, "city_relative": 1.85, "nearest_m": 310.0},
        "divvy": {"docks": 3, "arrivals_per_month": 2210.0, "city_relative": 0.94},
    }
    return _with_ui(
        GetBusynessResult,
        body,
        {
            "cta_stations": [{"lat": 41.9, "lng": -87.667, "name": UI_MARKER}],
            "divvy_docks": [{"lat": 41.901, "lng": -87.672, "name": UI_MARKER}],
        },
    )
