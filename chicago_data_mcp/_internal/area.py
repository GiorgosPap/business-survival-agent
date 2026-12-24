"""`resolve_area` (#28): a pg_trgm fuzzy match on the 77 official Community Area names, or a number 1-77."""

import re
from datetime import date

from chicago_data_mcp._internal.db import Database
from chicago_data_mcp.config import Matching
from chicago_data_mcp.mcp_result import MAX_CANDIDATES, ToolFailure
from contracts import CommunityArea, ToolError

CLOSEST_AREAS = 3
ASK_WHICH = "Ask the user which of the candidate Community Areas they meant."
DIRECTIONS = {"n": "north", "s": "south", "e": "east", "w": "west"}


async def resolve_area(db: Database, matching: Matching, name_or_number: str, as_of: date) -> CommunityArea:
    rows = await db.fetch(
        "SELECT id, name, score FROM resolve_area_as_of(%s, %s) ORDER BY score DESC, id LIMIT %s",
        (_spell_out_direction(name_or_number), as_of, MAX_CANDIDATES),
    )
    if not rows or rows[0]["score"] < matching.similarity_threshold:
        raise ToolFailure(
            ToolError(
                code="AREA_NOT_RECOGNISED",
                message="no official Community Area matches the name or number given",
                hint=ASK_WHICH,
                candidates=[_area(row).model_dump() for row in rows[:CLOSEST_AREAS]],
            )
        )
    # Areas just below the threshold count too: a best score barely above it is as doubtful as theirs.
    near_best = [row for row in rows if rows[0]["score"] - row["score"] < matching.ambiguity_margin]
    if len(near_best) > 1:
        raise ToolFailure(
            ToolError(
                code="AMBIGUOUS_MATCH",
                message="several official Community Areas fit the name given",
                hint=ASK_WHICH,
                candidates=[_area(row).model_dump() for row in near_best],
            )
        )
    return _area(rows[0])


def _spell_out_direction(name: str) -> str:
    # Left as a letter, it counts for so little that "w englewood" scores higher for Englewood than West Englewood.
    return re.sub(r"^([nsew])(?:\.\s*|\s+)(?=\w)", lambda m: DIRECTIONS[m[1].lower()] + " ", name, flags=re.IGNORECASE)


def _area(row: dict) -> CommunityArea:
    return CommunityArea(id=row["id"], name=row["name"])
