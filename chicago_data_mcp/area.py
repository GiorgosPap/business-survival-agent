"""`resolve_area` (#28): a pg_trgm fuzzy match on the 77 official Community Area names, or a number 1-77."""

from datetime import date

from contracts import ResolveAreaResult

from chicago_data_mcp.db import Database
from chicago_data_mcp.matching import SIMILARITY_THRESHOLD


class AreaNotRecognised(Exception):
    def __init__(self, closest: list[str]) -> None:
        super().__init__(f"no community area matches: closest are {closest}")
        self.closest = closest


async def resolve_area(db: Database, name_or_number: str, as_of: date) -> ResolveAreaResult:
    rows = await db.fetch(
        "SELECT id, name, score FROM resolve_area_as_of(%s, %s) ORDER BY score DESC LIMIT 3",
        (name_or_number, as_of),
    )
    if rows and rows[0]["score"] >= SIMILARITY_THRESHOLD:
        return ResolveAreaResult(id=rows[0]["id"], name=rows[0]["name"])
    raise AreaNotRecognised(closest=[row["name"] for row in rows])
