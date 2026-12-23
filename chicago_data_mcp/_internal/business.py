"""`find_business` (#28): a pg_trgm match on trading and legal names, over licences recorded before `as_of`."""

from datetime import date

from chicago_data_mcp._internal.db import Database
from chicago_data_mcp.config import Matching
from chicago_data_mcp.mcp_result import ToolFailure
from contracts import BusinessCandidate, BusinessUi, FindBusinessResult, ToolError

MAX_CANDIDATES = 5


async def find_business(
    db: Database, matching: Matching, name_query: str, community_area: int | None, as_of: date
) -> FindBusinessResult:
    rows = await db.fetch(
        "SELECT business_id, category, address, location_h3, status_on_as_of, trading_name, score "
        "FROM find_business_as_of(%s, %s, %s) ORDER BY score DESC LIMIT %s",
        (name_query, community_area, as_of, MAX_CANDIDATES),
    )
    fits = [row for row in rows if row["score"] >= matching.similarity_threshold]
    if not fits:
        raise ToolFailure(
            ToolError(
                code="NO_MATCH",
                message="no business matches the name given",
                hint="Ask the user for the exact name, or drop the Community Area filter.",
            )
        )
    candidates = [_candidate(row) for row in fits]
    if len(fits) > 1 and fits[0]["score"] - fits[1]["score"] < matching.ambiguity_margin:
        raise ToolFailure(
            ToolError(
                code="AMBIGUOUS_MATCH",
                message=f"{len(candidates)} businesses fit the name given",
                hint="Ask the user which business they meant.",
                candidates=[c.model_dump(mode="json") for c in candidates],
            )
        )
    return FindBusinessResult(**candidates[0].model_dump(), ui=BusinessUi(name=fits[0]["trading_name"]))


def _candidate(row: dict) -> BusinessCandidate:
    return BusinessCandidate(
        business_id=row["business_id"],
        category=row["category"],
        address=row["address"],
        location=row["location_h3"],
        status_on_as_of=row["status_on_as_of"],
    )
