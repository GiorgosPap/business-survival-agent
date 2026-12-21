"""Pulls the raw sources once into `data/raw/<source>/<pull date>/` (#32): `uv run python -m data.ingest`.

Raw files are never edited; `data.build` turns one snapshot into Postgres tables.
"""

import csv
import io
import json
import os
import sys
from datetime import UTC, date, datetime
from pathlib import Path

import httpx

PORTAL = "https://data.cityofchicago.org/resource"
RAW_DIR = Path(__file__).parent / "raw"
PAGE_SIZE = 100_000

# Source name -> (portal dataset ID, columns, a unique sort key so pages never overlap).
SOURCES: dict[str, tuple[str, tuple[str, ...], str]] = {
    "business_licenses": (
        "r5kz-chrr",
        (
            "license_id",
            "account_number",
            "site_number",
            "legal_name",
            "doing_business_as_name",
            "address",
            "city",
            "community_area",
            "license_code",
            "license_description",
            "business_activity",
            "application_type",
            "license_start_date",
            "expiration_date",
            "date_issued",
            "license_status",
            "license_status_change_date",
            "latitude",
            "longitude",
        ),
        "id",
    ),
    "community_areas": ("igwz-8jzy", ("area_numbe", "community"), "area_numbe"),
    "tracts_2010": ("74p9-q2aq", ("geoid10", "commarea"), "geoid10"),
}


def _page(dataset: str, columns: tuple[str, ...], order: str, offset: int) -> list[list[str]]:
    token = os.environ.get("SOCRATA_APP_TOKEN")
    response = httpx.get(
        f"{PORTAL}/{dataset}.csv",
        params={"$select": ",".join(columns), "$order": order, "$limit": PAGE_SIZE, "$offset": offset},
        headers={"X-App-Token": token} if token else {},
        timeout=600,
    )
    response.raise_for_status()
    _header, *rows = csv.reader(io.StringIO(response.text))
    return rows


def pull(source: str, snapshot: date) -> int:
    dataset, columns, order = SOURCES[source]
    folder = RAW_DIR / source / snapshot.isoformat()
    folder.mkdir(parents=True, exist_ok=True)
    partial = folder / "rows.csv.partial"
    total = 0
    with partial.open("w", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(columns)
        while rows := _page(dataset, columns, order, total):
            writer.writerows(rows)
            total += len(rows)
            print(f"{source}: {total} rows", flush=True)
            if len(rows) < PAGE_SIZE:
                break
    partial.rename(folder / "rows.csv")
    manifest = {"source": source, "dataset": dataset, "rows": total, "pulled_at": datetime.now(UTC).isoformat()}
    (folder / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return total


if __name__ == "__main__":
    for name in sys.argv[1:] or SOURCES:
        pull(name, date.today())
