import asyncio
import uuid
from collections.abc import Callable, Iterable
from datetime import date
from typing import Any

from pydantic import ValidationError

from contracts import CONTRACT_VERSION, TOOLS, AnswerEvent, QueryContext, RunFailed, RunStarted
from harness import evidentrace
from harness._internal.budget import Budget
from harness._internal.events import EventStream
from harness._internal.failures import failed
from harness._internal.mcp import McpServers
from harness.agent.context import RunCtx
from harness.agent.graph import build_graph
from harness.agent.prompts import Prompts
from harness.agent.result import RunResult
from harness.config import Config
from harness.tracing import LLM_CALL_NAMES, RunTrace


class ContractMismatch(RuntimeError):
    """A server was built from another contract version than the harness."""


class Harness:
    def __init__(self, config: Config) -> None:
        self._config = config
        self._prompts = Prompts(config.prompt_versions)
        self._servers = McpServers(config.servers)
        self._routing = dict(config.routing)
        self._model_names = {role: m.model for role, m in config.models.items()}
        self._models = {
            role: config.model_factory(m).model_copy(update={"name": LLM_CALL_NAMES[role]})
            for role, m in config.models.items()
        }
        self._graph = build_graph()
        self._limits = config.limits
        self._clock = config.clock
        self._latest_data_date: date | None = None
        self._tools: tuple[str, ...] = ()
        self._langfuse = config.langfuse()
        self._shipper = config.evidentrace()

    async def start(self) -> None:
        """Checks every server's contract version, and reads which tools they serve and the latest data date. Runs once."""
        if self._latest_data_date is not None:
            return
        versions, served = await self._servers.describe()
        wrong = {name: v for name, v in versions.items() if v != CONTRACT_VERSION}
        if wrong:
            found = ", ".join(f"{name} is {v}" for name, v in wrong.items())
            raise ContractMismatch(f"harness expects contract {CONTRACT_VERSION}; {found}")
        self._tools = tuple(name for name in TOOLS if name in served)
        self._latest_data_date = await self._servers.latest_data_date(self._config.data_date_server)

    async def call_tool(
        self, tool: str, args: dict[str, Any], *, as_of: date, exclude_business_ids: Iterable[str] = ()
    ) -> dict[str, Any] | None:
        """One tool call outside a Run, bound like one. None when the tool gives an error."""
        query = QueryContext(as_of=as_of, exclude_business_ids=list(exclude_business_ids), run_id=uuid.uuid4().hex)
        ok, payload = await self._servers.call(self._routing[tool], tool, args, query)
        return payload if ok else None

    async def run(
        self,
        question: str,
        *,
        as_of: date | None = None,
        exclude_business_ids: Iterable[str] = (),
        thread_id: str | None = None,
        on_event: Callable[[Any], None] | None = None,
    ) -> RunResult:
        """One Run: an answer or a couldn't-finish, returned as a value.

        With no `as_of`, the As-of Date is the latest loaded data date, never today.
        With no `thread_id`, the Run is a Conversation of its own and nothing of it is kept afterwards.
        """
        await self.start()
        as_of_defaulted = as_of is None
        as_of = as_of or self._latest_data_date
        single_turn = thread_id is None
        thread_id = thread_id or uuid.uuid4().hex
        query = QueryContext(as_of=as_of, exclude_business_ids=list(exclude_business_ids), run_id=uuid.uuid4().hex)
        events = EventStream(on_event)
        events.emit(RunStarted, run_id=query.run_id, thread_id=thread_id, question=question, as_of=as_of)
        budget = Budget(self._limits, self._clock, self._model_names)
        trace = RunTrace(self._langfuse)
        ctx = RunCtx(
            query=query,
            as_of_defaulted=as_of_defaulted,
            servers=self._servers,
            routing=self._routing,
            tools=self._tools,
            models=self._models,
            prompts=self._prompts,
            events=events,
            budget=budget,
            trace=trace,
        )
        metadata = {
            "run_id": query.run_id,
            "thread_id": thread_id,
            "as_of": as_of.isoformat(),
            "app_env": self._config.environment,
            "prompt_versions": dict(self._prompts.versions),
            "prompt_hashes": self._prompts.hashes,
            "models": self._model_names,
        }
        graph_config = {"configurable": {"thread_id": thread_id}, "callbacks": [budget, *trace.callbacks()]}
        with trace.run(question=question, metadata=metadata, session_id=thread_id):
            try:
                # The Langfuse callback can leave its span current after the graph ends; a task keeps that inside.
                state = await asyncio.create_task(
                    self._graph.ainvoke({"question": question}, graph_config, context=ctx)
                )
            except Exception as e:
                state = (await self._graph.aget_state(graph_config)).values
                state = {**state, "answer": None, **_harness_error(e)}
            result = _run_result(
                state,
                run_id=query.run_id,
                thread_id=thread_id,
                usage=budget.usage(),
                app_env=self._config.environment,
                prompt_versions=self._prompts.versions,
                prompt_hashes=self._prompts.hashes,
                models=self._model_names,
                trace_id=trace.trace_id,
            )
            if single_turn:
                await self._graph.checkpointer.adelete_thread(thread_id)
            outcome = result.answer.kind if result.answer else result.failure.reason
            text = _as_text(result)
            trace.finish(
                output=text,
                result=result.model_dump(mode="json", include={"answer", "failure"}),
                error=text if result.failure else None,
                metadata={"outcome": outcome, "usage": result.usage.model_dump()},
            )
        await trace.flush()
        evidentrace.ship(
            self._shipper,
            evidentrace.run_trace(
                question=question,
                run_id=query.run_id,
                thread_id=thread_id,
                state={**state, "answer": result.answer and state.get("answer")},
                outcome=outcome,
                final_output=result.model_dump(mode="json", include={"answer", "failure"}),
                metadata={**metadata, "usage": result.usage.model_dump()},
            ),
        )
        if result.answer:
            trace_url = await asyncio.to_thread(trace.url)
            events.emit(AnswerEvent, answer=result.answer.model_dump(mode="json"), trace_url=trace_url)
        else:
            events.emit(RunFailed, reason=result.failure.reason, detail=result.failure.detail)
        return result


def _as_text(result: RunResult) -> str:
    if result.answer:
        explanation = result.answer.explanation
        return "\n".join([explanation.headline.text, *(f"- {claim.text}" for claim in explanation.claims)])
    detail = result.failure.detail
    if isinstance(detail, list):
        detail = "; ".join(detail)
    return f"{result.failure.reason}: {detail}" if detail else result.failure.reason


def _harness_error(error: Exception) -> dict:
    return failed("harness_error", [f"{type(error).__name__}: {error}"])


def _run_result(state: dict, **fields: Any) -> RunResult:
    fields["tool_call_records"] = state.get("tool_call_records", [])
    try:
        return RunResult(answer=state.get("answer"), failure=state.get("failure"), **fields)
    except ValidationError as e:
        return RunResult(**_harness_error(e), **fields)
