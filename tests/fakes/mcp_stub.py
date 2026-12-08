import asyncio
import contextlib
import inspect
import json
import socket
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

import uvicorn
from mcp.server.mcpserver import Context, MCPServer
from mcp_types import CallToolResult, TextContent

from contracts import CONTRACT_VERSION, LATEST_DATA_DATE_URI, TOOLS


@dataclass
class StubCall:
    tool: str
    args: dict[str, Any]
    meta: dict[str, Any]


@dataclass
class StubServer:
    """An in-process MCP server (streamable HTTP) that returns canned replies and records each call.

    A reply holding a `code` key is sent as a tool error (isError=true); a str reply is sent as raw,
    unstructured text. The last reply of a tool repeats.
    """

    name: str
    tools: tuple[str, ...]
    contract_version: str = CONTRACT_VERSION
    latest_data_date: str | None = None
    calls: list[StubCall] = field(default_factory=list)
    data_date_reads: int = 0
    url: str = ""
    _replies: dict[str, list[dict]] = field(default_factory=dict)

    def reply(self, tool: str, *replies: dict | str) -> None:
        self._replies[tool] = list(replies)

    def calls_to(self, tool: str) -> list[StubCall]:
        return [c for c in self.calls if c.tool == tool]

    def _next_reply(self, tool: str) -> dict | str:
        queue = self._replies.get(tool)
        if not queue:
            raise AssertionError(f"stub {self.name}: no reply scripted for {tool}")
        return queue.pop(0) if len(queue) > 1 else queue[0]

    def _app(self):
        server = MCPServer(self.name, version=self.contract_version)
        for tool in self.tools:
            server.add_tool(self._handler(tool), name=tool, description=TOOLS[tool].description)
        if self.latest_data_date is not None:
            server.resource(LATEST_DATA_DATE_URI)(self._read_data_date)
        return server.streamable_http_app()

    def _read_data_date(self) -> str:
        self.data_date_reads += 1
        return self.latest_data_date

    def _handler(self, tool: str):
        # Loose `Any` parameters named after the contract fields, so the stub never rejects
        # what the harness sends: the harness's own checks are what tests exercise.
        fields = TOOLS[tool].args.model_fields

        async def handle(ctx: Context, **args: Any) -> CallToolResult:
            self.calls.append(StubCall(tool, args, dict(ctx.request_context.meta or {})))
            item = self._next_reply(tool)
            if isinstance(item, str):
                return CallToolResult(content=[TextContent(type="text", text=item)])
            return CallToolResult(
                content=[TextContent(type="text", text=json.dumps(item))],
                structured_content=item,
                is_error="code" in item,
            )

        params = [inspect.Parameter("ctx", inspect.Parameter.POSITIONAL_OR_KEYWORD, annotation=Context)]
        params += [
            inspect.Parameter(
                name,
                inspect.Parameter.KEYWORD_ONLY,
                annotation=Any,
                default=inspect.Parameter.empty if f.is_required() else None,
            )
            for name, f in fields.items()
        ]
        handle.__signature__ = inspect.Signature(params, return_annotation=CallToolResult)
        handle.__name__ = tool
        return handle


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@contextlib.asynccontextmanager
async def serve(stub: StubServer) -> AsyncIterator[StubServer]:
    port = _free_port()
    server = uvicorn.Server(
        uvicorn.Config(stub._app(), host="127.0.0.1", port=port, log_level="warning", lifespan="on")
    )
    task = asyncio.create_task(server.serve())
    while not server.started:
        if task.done():
            task.result()
        await asyncio.sleep(0.01)
    stub.url = f"http://127.0.0.1:{port}/mcp"
    try:
        yield stub
    finally:
        server.should_exit = True
        await task
