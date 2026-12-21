"""One normalised form for licence addresses and for the street a user names, so the two can be matched."""

import re
from dataclasses import dataclass

_DIRECTIONS = {"NORTH": "N", "SOUTH": "S", "EAST": "E", "WEST": "W", "N": "N", "S": "S", "E": "E", "W": "W"}

_SUFFIXES = {
    "AVENUE": "AVE", "AV": "AVE", "STREET": "ST", "BOULEVARD": "BLVD", "ROAD": "RD", "DRIVE": "DR",
    "PLACE": "PL", "COURT": "CT", "PARKWAY": "PKWY", "TERRACE": "TER", "LANE": "LN", "PLAZA": "PLZ",
    "SQUARE": "SQ", "HIGHWAY": "HWY", "EXPRESSWAY": "EXPY",
}  # fmt: skip
_KNOWN_SUFFIXES = {*_SUFFIXES.values(), "WAY", "ROW"}


@dataclass(frozen=True)
class Street:
    name: str
    direction: str | None = None
    suffix: str | None = None


@dataclass(frozen=True)
class StreetAddress:
    number: int
    street: Street


def parse_street(text: str) -> Street | None:
    """Drops whatever follows the street itself: a floor, a suite, a city."""
    tokens = re.sub(r"[^A-Z0-9 ]", " ", text.upper()).split()
    direction = _DIRECTIONS.get(tokens[0]) if len(tokens) > 1 else None
    if direction:
        tokens = tokens[1:]
    if not tokens:
        return None
    # Chicago's lettered streets put the suffix first: "Avenue L".
    if len(tokens) > 1 and tokens[0] in ("AVENUE", "AVE") and len(tokens[1]) == 1:
        return Street(f"AVENUE {tokens[1]}", direction)
    # From the second word on, because a name can start with one: "St Louis Ave".
    for i, token in enumerate(tokens[1:], start=1):
        suffix = _SUFFIXES.get(token, token)
        if suffix in _KNOWN_SUFFIXES:
            return Street(" ".join(tokens[:i]), direction, suffix)
    # Broadway has no suffix, so what follows its name is a floor or a suite.
    return Street(tokens[0], direction) if tokens[0] == "BROADWAY" else Street(" ".join(tokens), direction)


def parse_address(text: str) -> StreetAddress | None:
    match = re.match(r"\s*(\d+)\s*(?:-\s*\d+)?\s+(.+)", text)
    street = parse_street(match[2]) if match else None
    return StreetAddress(int(match[1]), street) if street else None
