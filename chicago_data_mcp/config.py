"""chicago-data-mcp's one config file: DB and geocoder connection, host and port.

Environment variables override the defaults: `DATABASE_URL`, `GEOCODER_BASE_URL`, `HOST`, `PORT`.
"""

import os
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Settings:
    database_url: str = field(
        default_factory=lambda: os.environ.get(
            "DATABASE_URL", "postgresql://app_readonly@127.0.0.1:5432/chicago"
        )
    )
    geocoder_base_url: str = field(
        default_factory=lambda: os.environ.get(
            "GEOCODER_BASE_URL", "https://geocoding.geo.census.gov/geocoder"
        )
    )
    host: str = field(default_factory=lambda: os.environ.get("HOST", "127.0.0.1"))
    port: int = field(default_factory=lambda: int(os.environ.get("PORT", "8001")))
