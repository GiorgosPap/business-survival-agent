"""chicago-data-mcp's one config file: DB and geocoder connection, host, port and name-matching thresholds.

Environment variables override the defaults: `DATABASE_URL`, `GEOCODER_BASE_URL`, `HOST`, `PORT`,
`SIMILARITY_THRESHOLD`, `AMBIGUITY_MARGIN`.
"""

import os
from dataclasses import dataclass, field


def _env_float(name: str, default: str) -> float:
    return float(os.environ.get(name, default))


@dataclass(frozen=True)
class Matching:
    """How `resolve_area` and `find_business` judge a pg_trgm name match.

    `ambiguity_margin` is our own choice, not one the spec (#28) makes: it only says several fits
    come back `AMBIGUOUS_MATCH`, not how close a second fit has to be to count.
    The two tools apply it differently: `find_business` counts only fits above `similarity_threshold`,
    `resolve_area` also counts areas just below it, because its best score may be barely above.
    """

    similarity_threshold: float = field(default_factory=lambda: _env_float("SIMILARITY_THRESHOLD", "0.3"))
    ambiguity_margin: float = field(default_factory=lambda: _env_float("AMBIGUITY_MARGIN", "0.1"))


# A licence stays "active" this long after it expires, because many renewals are recorded late (ADR 0001):
# of the unbroken ones, 60-75% are recorded by the expiry date and 85-92% within 90 days (2016-25).
LATE_RENEWAL_DAYS = 90


@dataclass(frozen=True)
class Settings:
    database_url: str = field(
        default_factory=lambda: os.environ.get(
            "DATABASE_URL", "postgresql://postgres:devpass@127.0.0.1:5432/chicago"
        )
    )
    geocoder_base_url: str = field(
        default_factory=lambda: os.environ.get(
            "GEOCODER_BASE_URL", "https://geocoding.geo.census.gov/geocoder"
        )
    )
    host: str = field(default_factory=lambda: os.environ.get("HOST", "127.0.0.1"))
    port: int = field(default_factory=lambda: int(os.environ.get("PORT", "8001")))
    matching: Matching = field(default_factory=Matching)
