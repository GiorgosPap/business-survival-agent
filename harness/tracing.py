"""Langfuse tracing: one trace per Run, a span per node, LLM call and tool call.

Tracing is on when `LANGFUSE_PUBLIC_KEY` is set (with `LANGFUSE_SECRET_KEY` and `LANGFUSE_BASE_URL`).
"""

import asyncio
import contextlib
import logging
import os
from collections.abc import Iterator
from typing import Any

import h3
from langchain_core.callbacks import BaseCallbackHandler
from langfuse import Langfuse, is_default_export_span, propagate_attributes
from langfuse.langchain import CallbackHandler
from opentelemetry.sdk.trace import ReadableSpan

from harness._internal.guards import h3_ids

log = logging.getLogger(__name__)

# Evaluators and dashboards filter on these names, so they name the step, not the model class.
LLM_CALL_NAMES = {"gather_facts": "gather-facts", "write_answer": "write-answer"}


def default_langfuse() -> Langfuse | None:
    return Langfuse(should_export_span=exports) if os.environ.get("LANGFUSE_PUBLIC_KEY") else None


def exports(span: ReadableSpan) -> bool:
    """Leaves out FastMCP's client spans: each repeats a harness tool span, with no input or output."""
    scope = span.instrumentation_scope
    return is_default_export_span(span) and not (scope and scope.name == "fastmcp")


class _InlineCallbackHandler(CallbackHandler):
    # In LangChain's default thread pool the node's span is never current in the node itself,
    # so tool spans would land on the root span.
    run_inline = True


def h3_latlng(value: Any) -> dict[str, tuple[float, float]]:
    """Every H3 ID in a JSON value, decoded to (lat, lng), so a trace shows places, not only IDs."""
    return {cell: h3.cell_to_latlng(cell) for cell in h3_ids(value) if h3.is_valid_cell(cell)}


class RunTrace:
    """The trace of one Run. With no Langfuse client every method does nothing."""

    def __init__(self, langfuse: Langfuse | None) -> None:
        self._langfuse = langfuse
        self._root: Any = None
        self.trace_id: str | None = None

    @contextlib.contextmanager
    def run(self, *, question: str, metadata: dict[str, Any], session_id: str) -> Iterator[None]:
        if self._langfuse is None:
            yield
            return
        with (
            self._langfuse.start_as_current_observation(as_type="agent", name="run", input=question) as root,
            propagate_attributes(session_id=session_id, trace_name="run", metadata=metadata),
        ):
            self._root = root
            self.trace_id = root.trace_id
            yield

    async def flush(self) -> None:
        """Sends the spans from a thread, so that a slow Langfuse does not stall other Runs."""
        if self._langfuse is not None:
            await asyncio.to_thread(self._langfuse.flush)

    def url(self) -> str | None:
        """The trace's page in the Langfuse UI, or None when tracing is off or Langfuse cannot be reached."""
        if self._langfuse is None or self.trace_id is None:
            return None
        try:
            # Looks up the project ID once per client, over the network.
            return self._langfuse.get_trace_url(trace_id=self.trace_id)
        except Exception as e:
            log.warning("no Langfuse trace link: %s: %s", type(e).__name__, e)
            return None

    def callbacks(self) -> list[BaseCallbackHandler]:
        if self._langfuse is None:
            return []
        # The handler finds its client by public key; without it, it would use the default client.
        return [_InlineCallbackHandler(public_key=self._langfuse._resources.public_key)]

    @contextlib.contextmanager
    def tool(self, name: str, args: dict[str, Any], *, result_id: str, server: str) -> Iterator["_ToolSpan"]:
        if self._langfuse is None:
            yield _ToolSpan(None)
            return
        with self._langfuse.start_as_current_observation(
            as_type="tool", name=name, input=args, metadata={"tool_result": result_id, "server": server}
        ) as span:
            yield _ToolSpan(span)

    def finish(self, *, output: str, result: Any, error: str | None, metadata: dict[str, Any]) -> None:
        """Adds what is known only at the end to the root span: `output` to read, `result` in full, outcome, usage."""
        if self._langfuse is None:
            return
        self._root.update(output=output, metadata={"result": result})
        if error:
            self._root.update(level="ERROR", status_message=error)
        # Entering sets the attributes on the active root span; no child span is left to propagate them to.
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
            status_message=None if ok else f"{llm_part.get('code')}: {llm_part.get('message')}",
            metadata={"h3_latlng": latlng, "ui": ui},
        )
