"""Binding the QueryContext a server must see on every call (#25, #26), and the one as-of-vs-data-date check."""

from datetime import date
from typing import Any

from pydantic import ValidationError

from chicago_data_mcp._internal.db import Database
from chicago_data_mcp.mcp_result import ToolFailure
from contracts import QUERY_CONTEXT_META_KEY, QueryContext, ToolError

# The LLM never sees the QueryContext (ADR 0003): these errors name the problem but never its values,
# and tell the LLM it cannot fix it, since the harness binds the QueryContext, not the LLM.
NOT_YOURS_TO_FIX = "The harness sets the QueryContext; do not retry or change your arguments."


def _invalid(message: str, hint: str = NOT_YOURS_TO_FIX) -> ToolFailure:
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
        raise _invalid("the call has no QueryContext")
    try:
        query = QueryContext.model_validate(raw)
    except ValidationError as e:
        raise _invalid("the QueryContext is malformed") from e
    latest = await latest_data_date(db)
    if latest is None:
        raise _invalid(NO_DATA_LOADED)
    if query.as_of > latest:
        raise _invalid("the QueryContext's as_of is after the latest loaded data date")
    return query
