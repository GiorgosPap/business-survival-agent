"""Checks on each tool call the LLM makes, before any server sees it."""

import re
from collections.abc import Collection, Iterable
from typing import Any

from pydantic import ValidationError

from contracts import H3_PATTERN, TOOLS, ToolError, invalid_arguments

_H3 = re.compile(H3_PATTERN)


def h3_ids(value: Any) -> set[str]:
    if isinstance(value, str):
        return {value} if _H3.match(value) else set()
    if isinstance(value, dict):
        value = value.values()
    elif not isinstance(value, list | tuple):
        return set()
    return set().union(*(h3_ids(v) for v in value))


def h3_ids_in_text(text: str) -> set[str]:
    """The IDs the user typed: the guard stops cells the LLM makes up, not cells it was asked about."""
    return h3_ids(re.findall(r"\w+", text))


def check_call(tool: str, args: dict, seen: Iterable[str], served: Collection[str]) -> ToolError | None:
    if tool not in served:
        return _invalid(f"unknown tool {tool!r}", f"Call one of: {', '.join(sorted(served))}.")
    try:
        TOOLS[tool].args.model_validate(args)
    except ValidationError as e:
        return invalid_arguments(tool, e)
    unseen = sorted(h3_ids(args) - set(seen))
    if unseen:
        return _invalid(
            f"H3 IDs not in the question or any earlier tool result: {', '.join(unseen)}",
            f"Use only H3 IDs from the user or a tool in this conversation; {', '.join(unseen)} came from nowhere. "
            "Get a site's ID from resolve_location first.",
        )
    return None


def _invalid(message: str, hint: str) -> ToolError:
    return ToolError(code="INVALID_ARGUMENT", message=message, hint=hint)
