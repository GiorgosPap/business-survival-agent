"""Binding the QueryContext a server must see on every call (#25, #26), and the one as-of-vs-data-date check."""

from datetime import date
from typing import Any

from mcp.server.mcpserver import Context
from mcp_types import CallToolResult
from pydantic import ValidationError

from contracts import QUERY_CONTEXT_META_KEY, QueryContext, ToolError

from chicago_data_mcp.db import Database
from chicago_data_mcp.mcp_result import fail


class InvalidQueryContext(Exception):
    def __init__(self, message: str, hint: str) -> None:
        super().__init__(message)
        self.hint = hint


async def latest_data_date(db: Database) -> date:
    [row] = await db.fetch("SELECT latest_data_date() AS latest")
    return row["latest"]


async def bind_query_context(
    db: Database, meta: dict[str, Any] | None, *, check_as_of_freshness: bool = True
) -> QueryContext:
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
    if check_as_of_freshness:
        latest = await latest_data_date(db)
        if query.as_of > latest:
            raise InvalidQueryContext(
                f"as_of {query.as_of} is after the latest loaded data date {latest}",
                f"Use an as_of on or before {latest}.",
            )
    return query


async def require_query_context(
    db: Database, ctx: Context, *, check_as_of_freshness: bool = True
) -> QueryContext | CallToolResult:
    """Every handler's first line: use the result as a `QueryContext`, or return it straight through on failure.

    `check_as_of_freshness=False` for tools that ignore `as_of` (#28 Implementation Decisions:
    resolve_location and resolve_area ignore it but still require the QueryContext) — there's
    nothing to validate the freshness of a value the tool never reads.
    """
    try:
        return await bind_query_context(
            db, dict(ctx.request_context.meta or {}), check_as_of_freshness=check_as_of_freshness
        )
    except InvalidQueryContext as e:
        return fail(ToolError(code="INVALID_ARGUMENT", message=str(e), hint=e.hint))
