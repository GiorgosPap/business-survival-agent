import json
import warnings
from collections.abc import Mapping
from datetime import date
from typing import Any

from langchain_core._api import LangChainBetaWarning

from contracts import LATEST_DATA_DATE_URI, QUERY_CONTEXT_META_KEY, QueryContext

with warnings.catch_warnings():
    warnings.simplefilter("ignore", LangChainBetaWarning)
    from langchain.mcp import MCPAdapter


class McpServers:
    """One MCP client per server. `langchain[mcp]` tools cannot send `_meta`, so calls go through the raw client."""

    def __init__(self, urls: Mapping[str, str]) -> None:
        self._clients = {name: MCPAdapter(url).client for name, url in urls.items()}

    async def contract_versions(self) -> dict[str, str]:
        versions = {}
        for name, client in self._clients.items():
            async with client:
                # #28 publishes the contract version as the server version in the MCP handshake.
                versions[name] = client.server_info.version
        return versions

    async def latest_data_date(self, server: str) -> date:
        client = self._clients[server]
        async with client:
            [content] = await client.read_resource(LATEST_DATA_DATE_URI)
        return date.fromisoformat(content.text.strip())

    async def call(
        self, server: str, tool: str, args: dict, query: QueryContext
    ) -> tuple[bool, dict[str, Any]]:
        """Returns (ok, payload): the full result (LLM part + `ui`) or the error payload; unreachable is `INTERNAL`."""
        client = self._clients[server]
        try:
            async with client:
                result = await client.call_tool_mcp(
                    tool, args, meta={QUERY_CONTEXT_META_KEY: query.model_dump(mode="json")}
                )
        except Exception as e:
            return False, {"code": "INTERNAL", "message": f"{server} unreachable: {type(e).__name__}"}
        payload = result.structured_content
        if payload is None:
            try:
                payload = json.loads(result.content[0].text)
            except (IndexError, AttributeError, json.JSONDecodeError):
                return False, {"code": "INTERNAL", "message": f"{server} sent a reply that is not JSON"}
        return not result.is_error, payload
