"""`resolve_area` (#28): a pg_trgm fuzzy match on the 77 official Community Area names, or a number 1-77."""

from datetime import date

from contracts import ResolveAreaResult, ToolError

from chicago_data_mcp.db import Database
from chicago_data_mcp.matching import SIMILARITY_THRESHOLD
from chicago_data_mcp.mcp_result import ToolFailure


async def resolve_area(db: Database, name_or_number: str, as_of: date) -> ResolveAreaResult:
    rows = await db.fetch(
        "SELECT id, name, score FROM resolve_area_as_of(%s, %s) ORDER BY score DESC LIMIT 3",
        (name_or_number, as_of),
    )
    if rows and rows[0]["score"] >= SIMILARITY_THRESHOLD:
        return ResolveAreaResult(id=rows[0]["id"], name=rows[0]["name"])
    raise ToolFailure(
        ToolError(
            code="AREA_NOT_RECOGNISED",
            message="no official Community Area matches the name or number given",
            hint="Ask the user which of the candidate Community Areas they meant.",
            candidates=[{"id": row["id"], "name": row["name"]} for row in rows],
        )
    )
