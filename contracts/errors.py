from typing import Literal

from pydantic import BaseModel, ValidationError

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

class FieldProblem(BaseModel):
    """One argument that breaks the tool's contract: its path and the rule it breaks, never the value sent."""

    field: str
    problem: str


class ToolError(BaseModel):
    """The one error payload of every tool (#28): an MCP result with isError=true."""

    code: ErrorCode
    message: str
    hint: str | None = None
    candidates: list[dict] | None = None
    fields: list[FieldProblem] | None = None


def invalid_arguments(tool: str, error: ValidationError) -> ToolError:
    """The `INVALID_ARGUMENT` for arguments that fail the tool's `*Args` model, from the harness or a server."""
    return ToolError(
        code="INVALID_ARGUMENT",
        message=f"arguments for {tool} break its contract",
        hint="Fix the arguments listed in `fields` and call again.",
        fields=[
            FieldProblem(field=".".join(map(str, err["loc"])) or "args", problem=err["msg"])
            for err in error.errors()
        ],
    )
