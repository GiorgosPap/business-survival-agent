"""`resolve_area` (#28): a pg_trgm fuzzy match on the 77 official Community Area names, or a number 1-77."""

from datetime import date

from chicago_data_mcp._internal.db import Database
from chicago_data_mcp.config import Matching
from chicago_data_mcp.mcp_result import ToolFailure
from contracts import CommunityArea, ToolError

CLOSEST_AREAS = 3


async def resolve_area(db: Database, matching: Matching, name_or_number: str, as_of: date) -> CommunityArea:
    rows = await db.fetch(
        "SELECT id, name, score FROM resolve_area_as_of(%s, %s) ORDER BY score DESC LIMIT %s",
        (name_or_number, as_of, CLOSEST_AREAS),
    )
    areas = [CommunityArea(id=row["id"], name=row["name"]) for row in rows]
    if rows and rows[0]["score"] >= matching.similarity_threshold:
        return areas[0]
    raise ToolFailure(
        ToolError(
            code="AREA_NOT_RECOGNISED",
            message="no official Community Area matches the name or number given",
            hint="Ask the user which of the candidate Community Areas they meant.",
            candidates=[area.model_dump() for area in areas],
        )
    )
