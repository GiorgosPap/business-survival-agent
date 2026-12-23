import operator
from dataclasses import dataclass
from typing import Annotated, Any, TypedDict

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages

from contracts import QueryContext
from harness._internal.budget import Budget
from harness._internal.events import EventStream
from harness._internal.mcp import McpServers
from harness.agent.prompts import Prompts
from harness.tracing import RunTrace


@dataclass(frozen=True)
class RunCtx:
    """LangGraph runtime context: fixed for the Run, never in graph state, never shown to the LLM."""

    query: QueryContext
    as_of_defaulted: bool
    servers: McpServers
    routing: dict[str, str]
    tools: tuple[str, ...]
    models: dict[str, BaseChatModel]
    prompts: Prompts
    events: EventStream
    budget: Budget
    trace: RunTrace


class State(TypedDict, total=False):
    question: str
    earlier_answers: Annotated[list[dict[str, Any]], operator.add]
    messages: Annotated[list[AnyMessage], add_messages]
    results: dict[str, dict[str, Any]]
    tool_call_records: list[dict[str, Any]]
    results_issued: int
    seen_h3: set[str]
    explanation: dict[str, Any] | None
    explanation_error: str | None
    answer: dict[str, Any] | None
    failure: dict[str, Any] | None
    usage: dict[str, Any]
