import time
import uuid
from collections.abc import Callable, Iterable
from datetime import date
from typing import Any

from agent.prompts import PROMPT_HASHES
from contracts import CONTRACT_VERSION, AnswerEvent, QueryContext, RunFailed, RunStarted
from harness.config import Config
from harness.context import RunCtx
from harness.events import EventStream
from harness.mcp import McpServers
from harness.result import RunResult
from harness.tracing import RunTrace


class ContractMismatch(RuntimeError):
    """A server was built from another contract version than the harness."""


class Harness:
    def __init__(self, config: Config) -> None:
        from agent.graph import build_graph

        self._config = config
        self._servers = McpServers(config.servers)
        self._routing = dict(config.routing)
        self._model_names = {role: m.model for role, m in config.models.items()}
        self._models = {role: config.model_factory(m) for role, m in config.models.items()}
        self._graph = build_graph()
        self._latest_data_date: date | None = None
        self._langfuse = config.langfuse()

    async def start(self) -> None:
        """Checks every server's contract version and reads the latest data date. Runs once."""
        if self._latest_data_date is not None:
            return
        versions = await self._servers.contract_versions()
        wrong = {name: v for name, v in versions.items() if v != CONTRACT_VERSION}
        if wrong:
            found = ", ".join(f"{name} is {v}" for name, v in wrong.items())
            raise ContractMismatch(f"harness expects contract {CONTRACT_VERSION}; {found}")
        self._latest_data_date = await self._servers.latest_data_date(self._config.data_date_server)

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
        """
        await self.start()
        as_of = as_of or self._latest_data_date
        thread_id = thread_id or uuid.uuid4().hex
        query = QueryContext(as_of=as_of, exclude_business_ids=list(exclude_business_ids), run_id=uuid.uuid4().hex)
        events = EventStream(on_event)
        events.emit(RunStarted, run_id=query.run_id, thread_id=thread_id, question=question, as_of=as_of)
        trace = RunTrace(self._langfuse)
        ctx = RunCtx(
            query=query, servers=self._servers, routing=self._routing, models=self._models, events=events, trace=trace
        )
        metadata = {
            "run_id": query.run_id,
            "thread_id": thread_id,
            "as_of": as_of.isoformat(),
            "prompt_hashes": PROMPT_HASHES,
            "models": self._model_names,
        }
        started = time.monotonic()
        with trace.run(question=question, metadata=metadata, session_id=thread_id):
            state = await self._graph.ainvoke(
                {"question": question},
                {"configurable": {"thread_id": thread_id}, "callbacks": trace.callbacks()},
                context=ctx,
            )
            result = RunResult(
                run_id=query.run_id,
                thread_id=thread_id,
                answer=state.get("answer"),
                failure=state.get("failure"),
                ledger=state["ledger"],
                prompt_hashes=PROMPT_HASHES,
                models=self._model_names,
                trace_id=trace.trace_id,
            )
            usage = {
                "tool_calls": len(result.ledger),
                "tokens": trace.tokens,
                "ms": int((time.monotonic() - started) * 1000),
            }
            outcome = result.answer.kind if result.answer else result.failure.reason
            trace.finish(
                output=result.model_dump(mode="json", include={"answer", "failure"}),
                metadata={"outcome": outcome, "usage": usage},
            )
        if result.answer:
            events.emit(AnswerEvent, answer=result.answer.model_dump(mode="json"))
        else:
            events.emit(RunFailed, reason=result.failure.reason, detail=result.failure.detail)
        return result
