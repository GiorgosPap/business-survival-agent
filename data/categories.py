"""Puts a Business in a Walk-in Category from its licences, by the rules in `categories.yaml` (#4)."""

import re
from collections.abc import Iterable
from pathlib import Path

import yaml

NOT_WALK_IN = "other"

_CONFIG = yaml.safe_load((Path(__file__).parent / "categories.yaml").read_text())
_BY_ACTIVITY = {a: c for c, v in _CONFIG["categories"].items() for a in v.get("activities", [])}
_BY_LICENCE_TYPE = {t: c for c, v in _CONFIG["categories"].items() for t in v.get("licence_types", [])}
_RANK = {category: i for i, category in enumerate(_CONFIG["precedence"])}
_WEAK = set(_CONFIG["weak_activities"])
_EXCLUDED_TYPES = set(_CONFIG["hard_exclude"]["licence_types"])
_EXCLUDED_ACTIVITIES = [p.lower() for p in _CONFIG["hard_exclude"]["activity_patterns"]]


def categorise(licences: Iterable[tuple[str, str]]) -> str | None:
    """The category of `(licence type, business activity)` pairs that start together; None when they say nothing."""
    types, activities = set(), set()
    for licence_type, activity in licences:
        types.add(licence_type)
        activities.update(a for a in re.split(r"\s*\|\s*", activity) if a)
    if types & _EXCLUDED_TYPES or any(p in a.lower() for a in activities for p in _EXCLUDED_ACTIVITIES):
        return NOT_WALK_IN
    found = {_BY_ACTIVITY[a] for a in activities - _WEAK if a in _BY_ACTIVITY}
    found |= {_BY_LICENCE_TYPE[t] for t in types if t in _BY_LICENCE_TYPE}
    found = found or {_BY_ACTIVITY[a] for a in activities & _WEAK}
    return min(found, key=_RANK.__getitem__) if found else None
