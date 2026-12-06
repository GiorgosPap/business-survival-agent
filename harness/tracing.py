"""Langfuse tracing: one trace per Run, a span per node, LLM call and tool call.

Tracing is on when `LANGFUSE_PUBLIC_KEY` is set (with `LANGFUSE_SECRET_KEY` and `LANGFUSE_BASE_URL`).
"""

import contextlib
import os
import re
from collections.abc import Iterator
from typing import Any

import h3
from langchain_core.callbacks import BaseCallbackHandler
from langfuse import Langfuse, propagate_attributes
from langfuse.langchain import CallbackHandler

H3_ID = re.compile(r"^[0-9a-f]{15}$")


def default_langfuse() -> Langfuse | None:
    return Langfuse() if os.environ.get("LANGFUSE_PUBLIC_KEY") else None


def h3_latlng(value: Any) -> dict[str, tuple[float, float]]:
    """Every H3 ID in a JSON value, decoded to (lat, lng), so a trace shows places, not only IDs (ADR 0003)."""
    found = {}
    if isinstance(value, dict):
        for v in value.values():
            found |= h3_latlng(v)
    elif isinstance(value, list | tuple):
        for v in value:
            found |= h3_latlng(v)
    elif isinstance(value, str) and H3_ID.match(value) and h3.is_valid_cell(value):
        found[value] = h3.cell_to_latlng(value)
    return found


class _TokenCounter(BaseCallbackHandler):
    def __init__(self) -> None:
        self.tokens = 0

    def on_llm_end(self, response, **kwargs: Any) -> None:
        for generations in response.generations:
            for g in generations:
                usage = getattr(getattr(g, "message", None), "usage_metadata", None) or {}
                self.tokens += usage.get("total_tokens", 0)


class RunTrace:
    """The trace of one Run. With no Langfuse client every method does nothing."""

    def __init__(self, langfuse: Langfuse | None) -> None:
        self._langfuse = langfuse
        self._tokens = _TokenCounter()
        self.trace_id: str | None = None

    @contextlib.contextmanager
    def run(self, *, question: str, metadata: dict[str, Any], session_id: str) -> Iterator[None]:
        if self._langfuse is None:
            yield
            return
        with (
            self._langfuse.start_as_current_observation(as_type="agent", name="run", input=question),
            propagate_attributes(session_id=session_id, trace_name="run", metadata=metadata),
        ):
            self.trace_id = self._langfuse.get_current_trace_id()
            yield
        self._langfuse.flush()

    def callbacks(self) -> list[BaseCallbackHandler]:
        if self._langfuse is None:
            return []
        # The handler finds its client by public key; without it, it would use the default client.
        return [CallbackHandler(public_key=self._langfuse._resources.public_key), self._tokens]

    @property
    def tokens(self) -> int:
        return self._tokens.tokens

    @contextlib.contextmanager
    def tool(self, name: str, args: dict[str, Any]) -> Iterator["_ToolSpan"]:
        if self._langfuse is None:
            yield _ToolSpan(None)
            return
        with self._langfuse.start_as_current_observation(as_type="tool", name=name, input=args) as span:
            yield _ToolSpan(span)

    def finish(self, *, output: Any, metadata: dict[str, Any]) -> None:
        """Adds what is known only at the end (outcome, usage) to the trace metadata, on the root span."""
        if self._langfuse is None:
            return
        self._langfuse.update_current_span(output=output)
        with propagate_attributes(metadata=metadata):
            pass


class _ToolSpan:
    def __init__(self, span: Any) -> None:
        self._span = span

    def done(self, *, args: dict[str, Any], ok: bool, llm_part: Any, ui: Any = None) -> None:
        if self._span is None:
            return
        latlng = {k: list(v) for k, v in (h3_latlng(args) | h3_latlng(llm_part)).items()}
        self._span.update(
            output=llm_part,
            level="DEFAULT" if ok else "ERROR",
            metadata={"h3_latlng": latlng, "ui": ui},
        )
