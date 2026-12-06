import uuid
from collections.abc import Callable, Iterable
from datetime import date
from typing import Any

from contracts import AnswerEvent, QueryContext, RunFailed, RunStarted
from harness.config import Config
from harness.context import RunCtx
from harness.events import EventStream
from harness.mcp import McpServers
from harness.result import RunResult


class Harness:
    def __init__(self, config: Config) -> None:
        from agent.graph import build_graph

        self._servers = McpServers(config.servers)
        self._routing = dict(config.routing)
        self._models = {role: config.model_factory(role) for role in ("tool_caller", "final_answer")}
        self._graph = build_graph()

    async def run(
        self,
        question: str,
        *,
        as_of: date,
        exclude_business_ids: Iterable[str] = (),
        thread_id: str | None = None,
        on_event: Callable[[Any], None] | None = None,
    ) -> RunResult:
        """One Run: an answer or a couldn't-finish, returned as a value."""
        thread_id = thread_id or uuid.uuid4().hex
        query = QueryContext(as_of=as_of, exclude_business_ids=list(exclude_business_ids), run_id=uuid.uuid4().hex)
        events = EventStream(on_event)
        events.emit(RunStarted, run_id=query.run_id, thread_id=thread_id, question=question, as_of=as_of)
        ctx = RunCtx(query=query, servers=self._servers, routing=self._routing, models=self._models, events=events)
        state = await self._graph.ainvoke(
            {"question": question}, {"configurable": {"thread_id": thread_id}}, context=ctx
        )
        result = RunResult(
            run_id=query.run_id,
            thread_id=thread_id,
            answer=state.get("answer"),
            failure=state.get("failure"),
            ledger=state["ledger"],
        )
        if result.answer:
            events.emit(AnswerEvent, answer=result.answer.model_dump(mode="json"))
        else:
            events.emit(RunFailed, reason=result.failure.reason, detail=result.failure.detail)
        return result
