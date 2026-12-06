import json
import warnings
from collections.abc import Mapping
from typing import Any

from langchain_core._api import LangChainBetaWarning

from contracts import QUERY_CONTEXT_META_KEY, QueryContext

with warnings.catch_warnings():
    warnings.simplefilter("ignore", LangChainBetaWarning)
    from langchain.mcp import MCPAdapter


class McpServers:
    """One MCP client per server. `langchain[mcp]` tools cannot send `_meta`, so calls go through the raw client."""

    def __init__(self, urls: Mapping[str, str]) -> None:
        self._clients = {name: MCPAdapter(url).client for name, url in urls.items()}

    async def call(
        self, server: str, tool: str, args: dict, query: QueryContext
    ) -> tuple[bool, dict[str, Any] | None]:
        """Returns (ok, payload): the full result (LLM part + `ui`), the error payload, or None if unreachable."""
        client = self._clients[server]
        try:
            async with client:
                result = await client.call_tool_mcp(
                    tool, args, meta={QUERY_CONTEXT_META_KEY: query.model_dump(mode="json")}
                )
        except Exception:
            return False, None
        payload = result.structured_content
        if payload is None:
            payload = json.loads(result.content[0].text)
        return not result.is_error, payload
