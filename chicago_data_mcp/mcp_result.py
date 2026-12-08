"""Turns a domain result or a `contracts.ToolError` into the one MCP result shape every tool returns (#28)."""

import json

from mcp_types import CallToolResult, TextContent
from pydantic import BaseModel

from contracts import ToolError


def ok(result: BaseModel) -> CallToolResult:
    payload = result.model_dump(mode="json", exclude_none=True)
    return CallToolResult(content=[TextContent(type="text", text=json.dumps(payload))], structured_content=payload)


def fail(error: ToolError) -> CallToolResult:
    payload = error.model_dump(mode="json", exclude_none=True)
    return CallToolResult(
        content=[TextContent(type="text", text=json.dumps(payload))], structured_content=payload, is_error=True
    )
