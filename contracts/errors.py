from typing import Literal

from pydantic import BaseModel

ErrorCode = Literal[
    "OUTSIDE_CHICAGO",
    "ADDRESS_NOT_FOUND",
    "AREA_NOT_RECOGNISED",
    "UNSUPPORTED_CATEGORY",
    "NO_MATCH",
    "AMBIGUOUS_MATCH",
    "INVALID_ARGUMENT",
    "INTERNAL",
]

DOMAIN_CODES: frozenset[str] = frozenset(
    {
        "OUTSIDE_CHICAGO",
        "ADDRESS_NOT_FOUND",
        "AREA_NOT_RECOGNISED",
        "UNSUPPORTED_CATEGORY",
        "NO_MATCH",
        "AMBIGUOUS_MATCH",
    }
)


class ToolError(BaseModel):
    """The one error payload of every tool (#28): an MCP result with isError=true."""

    code: ErrorCode
    message: str
    hint: str | None = None
    candidates: list[dict] | None = None
