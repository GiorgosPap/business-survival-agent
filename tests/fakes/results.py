"""Canned tool results, valid against `contracts`, for stub servers to return."""

from typing import Any

from contracts import ResolveLocationResult, ScoreOpeningsResult

CAFE_SITE = "8f2664c1a4d1a1a"
UI_MARKER = "UI-ONLY Kopi Café, 1200 N Milwaukee Ave"


def scored_opening(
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


def score_openings_result(*openings: dict[str, Any], ui: dict | None = None) -> dict[str, Any]:
    """A full `score_openings` result: the LLM part plus a `ui` part holding UI_MARKER."""
    body = {
        "openings": list(openings) or [scored_opening()],
        "too_close_to_call": [],
        "model_version": "b2n-test",
        "calibration_year": 2024,
    }
    ScoreOpeningsResult.model_validate(body)
    body["ui"] = ui if ui is not None else {"sites": [{"lat": 41.9, "lng": -87.67, "name": UI_MARKER}]}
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
    ResolveLocationResult.model_validate(body)
    body["ui"] = ui if ui is not None else {"lat": 41.9, "lng": -87.67, "name": UI_MARKER}
    return body
