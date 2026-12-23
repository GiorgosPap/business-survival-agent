"""Loads one raw snapshot into Postgres (#32, the part `street_history` needs): `uv run python -m data.build`.

Replaces every row the tables hold, so a rebuild from the same snapshot gives the same database.
"""

import csv
import os
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import h3
import psycopg

from chicago_data_mcp.address import parse_address
from chicago_data_mcp.config import Settings
from chicago_data_mcp.location import H3_RESOLUTION
from data.categories import NOT_WALK_IN, categorise
from data.ingest import RAW_DIR

CANCELLED_OR_REVOKED = {"AAC", "REV"}
UNKNOWN_AREAS = {"", "0"}

BUSINESS_COLUMNS = (
    "business_id", "legal_name", "trading_name", "category", "address", "location_h3", "community_area_id",
    "recorded_on", "ended_recorded_on", "street_number", "street_direction", "street_name", "street_suffix",
    "opening_date", "opening_recorded_on",
)  # fmt: skip
LICENCE_COLUMNS = (
    "licence_id", "business_id", "account_number", "licence_code", "application_type",
    "term_start", "term_end", "recorded_on", "ended_on",
)  # fmt: skip


@dataclass(frozen=True, slots=True)
class Licence:
    licence_id: str
    account_number: str
    site_number: str
    legal_name: str
    trading_name: str
    address: str
    community_area: str
    licence_code: str
    licence_type: str
    activity: str
    application_type: str
    term_start: date
    term_end: date
    recorded_on: date
    ended_on: date | None
    latitude: str
    longitude: str

    @property
    def business_id(self) -> str:
        return f"{self.account_number}-{self.site_number}"

    @property
    def last_day(self) -> date:
        return min(self.term_end, self.ended_on) if self.ended_on else self.term_end


def _date(text: str) -> date | None:
    return date.fromisoformat(text[:10]) if text else None


def read_licences(rows: Iterable[dict[str, str]], dropped: Counter) -> Iterator[Licence]:
    for row in rows:
        start, end, issued = (_date(row[c]) for c in ("license_start_date", "expiration_date", "date_issued"))
        if row["city"].strip().upper() != "CHICAGO":
            dropped["licence outside Chicago"] += 1
        elif not (start and end and issued):
            dropped["licence without term or issue date"] += 1
        elif end < start:
            dropped["licence that expires before it starts"] += 1
        else:
            yield Licence(
                licence_id=row["license_id"],
                account_number=row["account_number"],
                site_number=row["site_number"],
                legal_name=row["legal_name"],
                trading_name=row["doing_business_as_name"] or row["legal_name"],
                address=" ".join(row["address"].split()),
                community_area=row["community_area"],
                licence_code=row["license_code"],
                licence_type=sys.intern(row["license_description"]),
                activity=sys.intern(row["business_activity"]),
                application_type=sys.intern(row["application_type"]),
                term_start=start,
                term_end=end,
                recorded_on=issued,
                ended_on=_date(row["license_status_change_date"])
                if row["license_status"] in CANCELLED_OR_REVOKED
                else None,
                latitude=row["latitude"],
                longitude=row["longitude"],
            )


def _category(licences: list[Licence]) -> str:
    """From the licences that start on the opening date. Those from before the portal recorded activities
    say nothing, so the first later ones that do decide for an old Business."""
    by_start = defaultdict(list)
    for licence in licences:
        by_start[licence.term_start].append((licence.licence_type, licence.activity))
    found = (categorise(by_start[start]) for start in sorted(by_start))
    return next((category for category in found if category), NOT_WALK_IN)


def business_row(licences: list[Licence], snapshot: date, dropped: Counter) -> tuple | None:
    licences = sorted(licences, key=lambda x: (x.term_start, x.recorded_on, x.licence_id))
    first, latest = licences[0], licences[-1]
    located = next((x for x in reversed(licences) if x.latitude and x.longitude and x.community_area not in UNKNOWN_AREAS), None)
    if located is None:
        dropped["business without coordinates or community area"] += 1
        return None
    # The address the Business was first recorded at: a later record must not move it on or off a street (ADR 0001).
    earliest = min(licences, key=lambda x: (x.recorded_on, x.licence_id))
    address = parse_address(earliest.address)
    if address is None:
        dropped["business whose address has no street number (kept)"] += 1
    # A first record that is not an ISSUE is a move to this site, or a Business older than the portal.
    opening = min(
        (x for x in licences if x.term_start == first.term_start and x.application_type == "ISSUE"),
        key=lambda x: x.recorded_on,
        default=None,
    )
    last_day = max(x.last_day for x in licences)
    return (
        first.business_id,
        latest.legal_name,
        latest.trading_name,
        _category(licences),
        earliest.address,
        h3.latlng_to_cell(float(located.latitude), float(located.longitude), H3_RESOLUTION),
        int(located.community_area),
        min(x.recorded_on for x in licences),
        last_day if last_day < snapshot else None,
        address and address.number,
        address and address.street.direction,
        address and address.street.name,
        address and address.street.suffix,
        opening and opening.term_start,
        opening and opening.recorded_on,
    )


def _copy(conn: psycopg.Connection, table: str, columns: tuple[str, ...], rows: Iterable[tuple]) -> int:
    count = 0
    with conn.cursor().copy(f"COPY {table} ({', '.join(columns)}) FROM STDIN") as copy:
        for row in rows:
            copy.write_row(row)
            count += 1
    return count


def _raw(source: str, snapshot: date) -> Iterator[dict[str, str]]:
    with (RAW_DIR / source / snapshot.isoformat() / "rows.csv").open(newline="") as f:
        yield from csv.DictReader(f)


def latest_snapshot() -> date:
    return max(date.fromisoformat(p.parent.name) for p in (RAW_DIR / "business_licenses").glob("*/rows.csv"))


def build(database_url: str, snapshot: date) -> None:
    dropped: Counter = Counter()
    by_business: dict[str, list[Licence]] = defaultdict(list)
    for licence in read_licences(_raw("business_licenses", snapshot), dropped):
        by_business[licence.business_id].append(licence)
    businesses = [row for x in by_business.values() if (row := business_row(x, snapshot, dropped))]
    with psycopg.connect(database_url) as conn:
        conn.execute("TRUNCATE community_areas, tract_community_area, businesses, licences CASCADE")
        areas = ((int(r["area_numbe"]), r["community"].title()) for r in _raw("community_areas", snapshot))
        tracts = ((r["geoid10"], int(r["commarea"])) for r in _raw("tracts_2010", snapshot))
        loaded = {
            "community_areas": _copy(conn, "community_areas", ("id", "name"), areas),
            "tract_community_area": _copy(conn, "tract_community_area", ("tract_geoid", "community_area_id"), tracts),
            "businesses": _copy(conn, "businesses", BUSINESS_COLUMNS, businesses),
            "licences": _copy(
                conn,
                "licences",
                LICENCE_COLUMNS,
                (
                    (x.licence_id, x.business_id, x.account_number, x.licence_code, x.application_type,
                     x.term_start, x.term_end, x.recorded_on, x.ended_on)
                    for licences in by_business.values()
                    for x in licences
                ),
            ),
        }  # fmt: skip
    with psycopg.connect(database_url, autocommit=True) as conn:
        conn.execute("ANALYZE")
    for table, count in loaded.items():
        print(f"loaded  {count:>9,}  {table}")
    for reason, count in dropped.most_common():
        print(f"dropped {count:>9,}  {reason}")
    openings = Counter((row[3], row[13].year) for row in businesses if row[13] and 2020 <= row[13].year <= 2023)
    print("\nOpenings 2020-23 per category (compare with the table in #4):")
    for category in sorted({c for c, _ in openings}):
        print(f"  {category:<24}{sum(openings[category, y] for y in range(2020, 2024)):>7,}")


if __name__ == "__main__":
    chosen = date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else latest_snapshot()
    build(os.environ.get("DATABASE_URL", Settings().database_url), chosen)
