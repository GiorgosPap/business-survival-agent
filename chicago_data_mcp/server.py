"""The chicago-data-mcp server (#28): `resolve_location`, `resolve_area`, `find_business` and `street_history`.

`get_neighbourhood` is left for a follow-up ticket, waiting on the Features & baselines field lists (#33).
"""

import contextlib
import inspect
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ResourceError
from mcp_types import CallToolResult
from pydantic import BaseModel, ValidationError

from chicago_data_mcp._internal.area import resolve_area
from chicago_data_mcp._internal.business import find_business
from chicago_data_mcp._internal.db import Database
from chicago_data_mcp._internal.geocoder import CensusGeocoder
from chicago_data_mcp._internal.street import street_history
from chicago_data_mcp.config import Settings
from chicago_data_mcp.location import resolve_location
from chicago_data_mcp.mcp_result import ToolFailure, to_mcp
from chicago_data_mcp.query_context import NO_DATA_LOADED, bind_query_context, latest_data_date
from contracts import CONTRACT_VERSION, LATEST_DATA_DATE_URI, TOOLS, QueryContext, ToolError, invalid_arguments

logger = logging.getLogger(__name__)

ToolRunner = Callable[[Any, QueryContext], Awaitable[BaseModel]]


def build_app(settings: Settings, db: Database | None = None, geocoder: CensusGeocoder | None = None) -> MCPServer:
    db = db or Database(settings.database_url)
    geocoder = geocoder or CensusGeocoder(settings.geocoder_base_url)

    @contextlib.asynccontextmanager
    async def lifespan(_: MCPServer) -> AsyncIterator[dict]:
        await db.open()
        try:
            yield {}
        finally:
            await db.close()

    server = MCPServer("chicago-data-mcp", version=CONTRACT_VERSION, lifespan=lifespan)

    _add_tool(server, db, "resolve_location", lambda args, query: resolve_location(db, geocoder, args.address, query.as_of))
    _add_tool(server, db, "resolve_area", lambda args, query: resolve_area(db, settings.matching, args.name_or_number, query.as_of))
    _add_tool(
        server,
        db,
        "find_business",
        lambda args, query: find_business(db, settings.matching, args.name_query, args.community_area, query.as_of),
    )

    _add_tool(
        server, db, "street_history", lambda args, query: street_history(db, args, query.exclude_business_ids, query.as_of)
    )

    @server.resource(LATEST_DATA_DATE_URI)
    async def read_latest_data_date() -> str:
        latest = await latest_data_date(db)
        if latest is None:
            raise ResourceError(NO_DATA_LOADED)
        return latest.isoformat()

    return server


def _add_tool(server: MCPServer, db: Database, name: str, run: ToolRunner) -> None:
    """Registers `run` behind the one path every tool shares: QueryContext, contract args, then the error payload.

    The handler takes loose `Any` parameters so the SDK never rejects arguments itself: its
    rejection is a bare text result the harness can only read as `INTERNAL`, never the
    `INVALID_ARGUMENT` the LLM can repair (#28). The contract's `*Args` model checks them instead.
    """
    spec = TOOLS[name]

    async def handle(ctx: Context, **raw: Any) -> CallToolResult:
        try:
            query = await bind_query_context(db, ctx.request_context.meta)
            try:
                args = spec.args.model_validate({k: v for k, v in raw.items() if v is not None})
            except ValidationError as e:
                raise ToolFailure(invalid_arguments(name, e)) from e
            return to_mcp(await run(args, query))
        except ToolFailure as e:
            return to_mcp(e.error)
        except Exception:
            logger.exception("tool %s failed unexpectedly", name)
            return to_mcp(ToolError(code="INTERNAL", message=f"{name} failed unexpectedly"))

    params = [inspect.Parameter("ctx", inspect.Parameter.POSITIONAL_OR_KEYWORD, annotation=Context)]
    params += [
        inspect.Parameter(field, inspect.Parameter.KEYWORD_ONLY, annotation=Any, default=None)
        for field in spec.args.model_fields
    ]
    handle.__signature__ = inspect.Signature(params, return_annotation=CallToolResult)
    server.add_tool(handle, name=name, description=spec.description)

