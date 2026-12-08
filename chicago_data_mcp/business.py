"""`find_business` (#28): a pg_trgm match on trading and legal names, over licences recorded before `as_of`."""

from datetime import date

from contracts import BusinessCandidate, FindBusinessResult

from chicago_data_mcp.db import Database
from chicago_data_mcp.matching import SIMILARITY_THRESHOLD

# The spec (#28) only says several fits come back `AMBIGUOUS_MATCH`; it does not say how close a
# second fit has to be to count. This margin is our own choice, not one the spec makes.
AMBIGUITY_MARGIN = 0.1
MAX_CANDIDATES = 5


class NoMatch(Exception):
    pass


class AmbiguousMatch(Exception):
    def __init__(self, candidates: list[BusinessCandidate]) -> None:
        super().__init__(f"{len(candidates)} businesses fit")
        self.candidates = candidates


async def find_business(
    db: Database, name_query: str, community_area: int | None, as_of: date
) -> FindBusinessResult:
    rows = await db.fetch(
        "SELECT business_id, category, address, location_h3, status_on_as_of, score "
        "FROM find_business_as_of(%s, %s, %s) ORDER BY score DESC LIMIT %s",
        (name_query, community_area, as_of, MAX_CANDIDATES),
    )
    fits = [row for row in rows if row["score"] >= SIMILARITY_THRESHOLD]
    if not fits:
        raise NoMatch(f"no business matches {name_query!r}")
    candidates = [_candidate(row) for row in fits]
    if len(fits) > 1 and fits[0]["score"] - fits[1]["score"] < AMBIGUITY_MARGIN:
        raise AmbiguousMatch(candidates)
    return FindBusinessResult(**candidates[0].model_dump())


def _candidate(row: dict) -> BusinessCandidate:
    return BusinessCandidate(
        business_id=row["business_id"],
        category=row["category"],
        address=row["address"],
        location=row["location_h3"],
        status_on_as_of=row["status_on_as_of"],
    )
