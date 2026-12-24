"""`find_business` (#28): a pg_trgm match on trading and legal names, over licences recorded before `as_of`."""

from datetime import date

from chicago_data_mcp._internal.db import Database
from chicago_data_mcp.config import LATE_RENEWAL_DAYS, Matching
from chicago_data_mcp.mcp_result import MAX_CANDIDATES, ToolFailure
from contracts import BusinessCandidate, BusinessUi, FindBusinessResult, ToolError


async def find_business(
    db: Database, matching: Matching, name_query: str, community_area: int | None, as_of: date
) -> FindBusinessResult:
    rows = await db.fetch(
        "SELECT business_id, category, address, location_h3, status_on_as_of, trading_name, score "
        "FROM find_business_as_of(%s, %s, %s::real, %s, %s) "
        "ORDER BY score DESC, status_on_as_of = 'active' DESC, business_id LIMIT %s",
        (name_query, community_area, matching.similarity_threshold, LATE_RENEWAL_DAYS, as_of, MAX_CANDIDATES),
    )
    if not rows:
        raise ToolFailure(
            ToolError(
                code="NO_MATCH",
                message="no business matches the name given",
                hint="Ask the user for the exact name, or drop the Community Area filter.",
            )
        )
    fits = [row for row in rows if rows[0]["score"] - row["score"] < matching.ambiguity_margin]
    candidates = [_candidate(row) for row in fits]
    if len(candidates) > 1:
        raise ToolFailure(
            ToolError(
                code="AMBIGUOUS_MATCH",
                message=f"several businesses fit the name given; `candidates` holds the closest, at most {MAX_CANDIDATES}",
                hint="Ask the user which business they meant, or which Community Area it is in.",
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
