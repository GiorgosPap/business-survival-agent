"""`street_history` (#55): Openings, Exits and Lapses per year on a stretch of street, as recorded before `as_of`."""

from collections import Counter
from collections.abc import Sequence
from datetime import date, timedelta

from chicago_data_mcp._internal.db import Database
from chicago_data_mcp.address import street_readings
from chicago_data_mcp.config import LATE_RENEWAL_DAYS
from chicago_data_mcp.mcp_result import ToolFailure
from contracts import WALK_IN_CATEGORIES, StreetHistoryArgs, StreetHistoryResult, StreetTotals, ToolError, YearCounts

MAX_RECENT_EXITS = 20
NOT_RENEWED = "not renewed (as of this date)"


async def street_history(
    db: Database, args: StreetHistoryArgs, exclude_business_ids: Sequence[str], as_of: date
) -> StreetHistoryResult:
    if args.category is not None and args.category not in WALK_IN_CATEGORIES:
        raise ToolFailure(
            ToolError(
                code="UNSUPPORTED_CATEGORY",
                message="the category is not one of the Walk-in Categories",
                hint="Use one of the candidate category IDs, or leave the category out to count all of them.",
                candidates=[{"category": category} for category in WALK_IN_CATEGORIES],
            )
        )
    readings = street_readings(args.street)
    if not readings:
        raise ToolFailure(
            ToolError(code="INVALID_ARGUMENT", message="the street has no name", hint="Give a name like 'N Milwaukee Ave'.")
        )
    low, high = sorted((args.from_number, args.to_number))
    for street in readings:
        spells = await db.fetch(
            "SELECT * FROM street_spells_as_of(%s, %s, %s, %s, %s, %s::text[], %s)",
            (street.name, street.direction, street.suffix, low, high, list(exclude_business_ids), as_of),
        )
        if spells:
            break
    if not spells:
        raise ToolFailure(
            ToolError(
                code="NO_MATCH",
                message="no walk-in business has ever been licensed on that stretch of street",
                hint="Check the street name, its direction (N, S, E or W) and the house numbers with the user.",
            )
        )
    directions = sorted({row["street_direction"] for row in spells if row["street_direction"]})
    if len(directions) > 1:
        raise ToolFailure(
            ToolError(
                code="AMBIGUOUS_MATCH",
                message="those house numbers exist on both halves of the street",
                hint="Call again with one of the candidate directions in front of the street name.",
                candidates=[{"direction": direction} for direction in directions],
            )
        )
    return _count([row for row in spells if args.category in (None, row["category"])], args.years, as_of)


def _count(spells: list[dict], years: int, as_of: date) -> StreetHistoryResult:
    active_since = as_of - timedelta(days=LATE_RENEWAL_DAYS)
    last_spells = [row for row in spells if not row["lapsed"]]
    exits = [row for row in last_spells if row["spell_end"] < active_since and not row["relocated"]]
    opened = {row["business_id"]: row["opening_date"].year for row in spells if row["opening_date"]}

    openings_by_year = Counter(opened.values())
    exits_by_year = Counter(row["spell_end"].year for row in exits)
    lapses_by_year = Counter(row["spell_end"].year for row in spells if row["lapsed"])
    by_year = [
        YearCounts(year=y, openings=openings_by_year[y], exits=exits_by_year[y], lapses=lapses_by_year[y])
        for y in range(as_of.year - years + 1, as_of.year + 1)
    ]
    recent = sorted(
        (row for row in exits if row["spell_end"].year >= by_year[0].year), key=lambda row: row["spell_end"], reverse=True
    )
    return StreetHistoryResult(
        by_year=by_year,
        totals=StreetTotals(
            openings=sum(y.openings for y in by_year),
            exits=sum(y.exits for y in by_year),
            lapses=sum(y.lapses for y in by_year),
        ),
        active_on_as_of=sum(row["spell_end"] >= active_since and not row["relocated"] for row in last_spells),
        recent_exits=[
            {
                "business_id": row["business_id"],
                "category": row["category"],
                "licence_ended_on": row["spell_end"].isoformat(),
                "status": NOT_RENEWED,
            }
            for row in recent[:MAX_RECENT_EXITS]
        ],
    )
