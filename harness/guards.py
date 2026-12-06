"""Checks on each tool call the LLM makes, before any server sees it."""

import re
from collections.abc import Iterable
from typing import Any

from pydantic import ValidationError

from contracts import H3_PATTERN, TOOLS, ToolError

_H3 = re.compile(H3_PATTERN)


def h3_ids(value: Any) -> set[str]:
    """Every H3 ID anywhere in a JSON value."""
    if isinstance(value, str):
        return {value} if _H3.match(value) else set()
    if isinstance(value, dict):
        value = value.values()
    elif not isinstance(value, list | tuple):
        return set()
    return set().union(*(h3_ids(v) for v in value))


def check_call(tool: str, args: dict, seen: Iterable[str]) -> ToolError | None:
    spec = TOOLS.get(tool)
    if spec is None:
        return _invalid(f"unknown tool {tool!r}", f"Call one of: {', '.join(sorted(TOOLS))}.")
    try:
        spec.args.model_validate(args)
    except ValidationError as e:
        problems = "; ".join(f"{'.'.join(map(str, err['loc'])) or 'args'}: {err['msg']}" for err in e.errors())
        return _invalid(f"arguments for {tool} break its contract", f"Fix these arguments: {problems}.")
    unseen = sorted(h3_ids(args) - set(seen))
    if unseen:
        return _invalid(
            f"H3 IDs not returned by any earlier tool result: {', '.join(unseen)}",
            f"Use only H3 IDs a tool gave you in this conversation; {', '.join(unseen)} came from nowhere. "
            "Get a site's ID from resolve_location first.",
        )
    return None


def _invalid(message: str, hint: str) -> ToolError:
    return ToolError(code="INVALID_ARGUMENT", message=message, hint=hint)
