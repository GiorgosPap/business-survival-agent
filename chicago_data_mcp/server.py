"""The chicago-data-mcp server (#28): `resolve_location`, `resolve_area` and `find_business`.

`street_history` is left for a follow-up ticket; it needs the licence table the Data & labels
pipeline (#17) has not been built yet. `get_neighbourhood` belongs to the same follow-up, waiting
on the Features & baselines field lists (#18).
"""

import contextlib
from collections.abc import AsyncIterator

from mcp.server.mcpserver import Context, MCPServer
from mcp_types import CallToolResult

from contracts import (
    CONTRACT_VERSION,
    LATEST_DATA_DATE_URI,
    TOOLS,
    ToolError,
)

from chicago_data_mcp.area import AreaNotRecognised
from chicago_data_mcp.area import resolve_area as resolve_area_domain
from chicago_data_mcp.business import AmbiguousMatch, NoMatch
from chicago_data_mcp.business import find_business as find_business_domain
from chicago_data_mcp.config import Settings
from chicago_data_mcp.db import Database
from chicago_data_mcp.geocoder import AddressNotFound, CensusGeocoder, OutsideChicago
from chicago_data_mcp.location import TractNotMapped
from chicago_data_mcp.location import resolve_location as resolve_location_domain
from chicago_data_mcp.mcp_result import fail, ok
from chicago_data_mcp.query_context import InvalidQueryContext, bind_query_context, latest_data_date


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

    async def handle_resolve_location(ctx: Context, address: str) -> CallToolResult:
        try:
            query = await bind_query_context(db, dict(ctx.request_context.meta or {}))
        except InvalidQueryContext as e:
            return fail(ToolError(code="INVALID_ARGUMENT", message=str(e), hint=e.hint))
        try:
            result = await resolve_location_domain(db, geocoder, address, query.as_of)
        except OutsideChicago:
            return fail(ToolError(code="OUTSIDE_CHICAGO", message=f"{address!r} is outside Chicago"))
        except AddressNotFound:
            return fail(
                ToolError(
                    code="ADDRESS_NOT_FOUND",
                    message=f"no geocoder match for {address!r}",
                    hint="Ask the user to rephrase the address, e.g. with a ZIP code.",
                )
            )
        except TractNotMapped as e:
            return fail(ToolError(code="INTERNAL", message=f"tract {e} has no Community Area mapping"))
        return ok(result)

    async def handle_resolve_area(ctx: Context, name_or_number: str) -> CallToolResult:
        try:
            query = await bind_query_context(db, dict(ctx.request_context.meta or {}))
        except InvalidQueryContext as e:
            return fail(ToolError(code="INVALID_ARGUMENT", message=str(e), hint=e.hint))
        try:
            result = await resolve_area_domain(db, name_or_number, query.as_of)
        except AreaNotRecognised as e:
            return fail(
                ToolError(
                    code="AREA_NOT_RECOGNISED",
                    message=f"{name_or_number!r} does not match an official Community Area",
                    hint=f"The closest official names are: {', '.join(e.closest)}.",
                )
            )
        return ok(result)

    async def handle_find_business(
        ctx: Context, name_query: str, community_area: int | None = None
    ) -> CallToolResult:
        try:
            query = await bind_query_context(db, dict(ctx.request_context.meta or {}))
        except InvalidQueryContext as e:
            return fail(ToolError(code="INVALID_ARGUMENT", message=str(e), hint=e.hint))
        try:
            result = await find_business_domain(db, name_query, community_area, query.as_of)
        except NoMatch:
            return fail(
                ToolError(
                    code="NO_MATCH",
                    message=f"no business matches {name_query!r}",
                    hint="Ask the user for the exact name, or drop the Community Area filter.",
                )
            )
        except AmbiguousMatch as e:
            return fail(
                ToolError(
                    code="AMBIGUOUS_MATCH",
                    message=f"{len(e.candidates)} businesses fit {name_query!r}",
                    hint="Ask the user which business they meant.",
                    candidates=[c.model_dump(mode="json") for c in e.candidates],
                )
            )
        return ok(result)

    server.add_tool(handle_resolve_location, name="resolve_location", description=TOOLS["resolve_location"].description)
    server.add_tool(handle_resolve_area, name="resolve_area", description=TOOLS["resolve_area"].description)
    server.add_tool(handle_find_business, name="find_business", description=TOOLS["find_business"].description)

    @server.resource(LATEST_DATA_DATE_URI)
    async def read_latest_data_date() -> str:
        return (await latest_data_date(db)).isoformat()

    return server
