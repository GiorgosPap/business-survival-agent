"""Binding the QueryContext a server must see on every call (#25, #26), and the one as-of-vs-data-date check."""

from datetime import date
from typing import Any

from pydantic import ValidationError

from contracts import QUERY_CONTEXT_META_KEY, QueryContext, ToolError

from chicago_data_mcp.db import Database
from chicago_data_mcp.mcp_result import ToolFailure


def _invalid(message: str, hint: str) -> ToolFailure:
    return ToolFailure(ToolError(code="INVALID_ARGUMENT", message=message, hint=hint))


NO_DATA_LOADED = "no Business data is loaded yet, so no as_of can be served"


async def latest_data_date(db: Database) -> date | None:
    """None while the database holds no Business."""
    [row] = await db.fetch("SELECT latest_data_date() AS latest")
    return row["latest"]


async def bind_query_context(db: Database, meta: dict[str, Any] | None) -> QueryContext:
    """Every tool checks as_of freshness, even ones that ignore as_of (#28): one QueryContext is valid everywhere or nowhere."""
    raw = dict(meta or {}).get(QUERY_CONTEXT_META_KEY)
    if raw is None:
        raise _invalid(
            "missing QueryContext",
            "Every call needs a QueryContext in `_meta`; the harness injects it, not you.",
        )
    try:
        query = QueryContext.model_validate(raw)
    except ValidationError as e:
        raise _invalid(f"malformed QueryContext: {e}", "Fix the QueryContext's as_of, exclude_business_ids and run_id.") from e
    latest = await latest_data_date(db)
    if latest is None:
        raise _invalid(NO_DATA_LOADED, "Load the licence data; no tool can answer until then.")
    if query.as_of > latest:
        raise _invalid(
            f"as_of {query.as_of} is after the latest loaded data date {latest}",
            f"Use an as_of on or before {latest}.",
        )
    return query
