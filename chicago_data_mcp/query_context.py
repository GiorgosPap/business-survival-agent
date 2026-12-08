"""Binding the QueryContext a server must see on every call (#25, #26), and the one as-of-vs-data-date check."""

from datetime import date
from typing import Any

from pydantic import ValidationError

from contracts import QUERY_CONTEXT_META_KEY, QueryContext

from chicago_data_mcp.db import Database


class InvalidQueryContext(Exception):
    def __init__(self, message: str, hint: str) -> None:
        super().__init__(message)
        self.hint = hint


async def latest_data_date(db: Database) -> date:
    [row] = await db.fetch("SELECT latest_data_date() AS latest")
    return row["latest"]


async def bind_query_context(db: Database, meta: dict[str, Any] | None) -> QueryContext:
    raw = dict(meta or {}).get(QUERY_CONTEXT_META_KEY)
    if raw is None:
        raise InvalidQueryContext(
            "missing QueryContext",
            "Every call needs a QueryContext in `_meta`; the harness injects it, not you.",
        )
    try:
        query = QueryContext.model_validate(raw)
    except ValidationError as e:
        raise InvalidQueryContext(f"malformed QueryContext: {e}", "Fix the QueryContext's as_of, exclude_business_ids and run_id.") from e
    latest = await latest_data_date(db)
    if query.as_of > latest:
        raise InvalidQueryContext(
            f"as_of {query.as_of} is after the latest loaded data date {latest}",
            f"Use an as_of on or before {latest}.",
        )
    return query
