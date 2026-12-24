"""Turns a domain result or a `contracts.ToolError` into the one MCP result shape every tool returns (#28)."""

import json

from mcp_types import CallToolResult, TextContent
from pydantic import BaseModel

from contracts import ToolError

# The most candidates an `AMBIGUOUS_MATCH` may carry (#28).
MAX_CANDIDATES = 5


class ToolFailure(Exception):
    """A domain answer that isn't a result ("outside Chicago", "no match"): carries the `ToolError` to send."""

    def __init__(self, error: ToolError) -> None:
        super().__init__(error.message)
        self.error = error


def to_mcp(payload: BaseModel) -> CallToolResult:
    data = payload.model_dump(mode="json", exclude_none=True)
    return CallToolResult(
        content=[TextContent(type="text", text=json.dumps(data))],
        structured_content=data,
        is_error=isinstance(payload, ToolError),
    )
