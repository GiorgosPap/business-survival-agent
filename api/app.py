"""The Runs API (#29): start a Run, stream its events over SSE, read them back.

Runs and Conversations live in memory and are lost on restart.
"""

import asyncio
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from contracts import AnswerEvent, Event, RunFailed, RunStarted
from harness import Harness


class RunRequest(BaseModel):
    question: str
    thread_id: str | None = None


class RunCreated(BaseModel):
    run_id: str


class _Run:
    """One Run's events so far, and a way to wait for the next one."""

    def __init__(self) -> None:
        self.events: list[Event] = []
        self._changed = asyncio.Event()
        self._started: asyncio.Future[str] = asyncio.get_running_loop().create_future()
        self._task: asyncio.Task | None = None

    async def start(self, harness: Harness, question: str, thread_id: str) -> str:
        """Starts the Run and returns its run_id once `run_started` is out."""
        self._task = asyncio.create_task(harness.run(question, thread_id=thread_id, on_event=self._append))
        self._task.add_done_callback(self._ended)
        return await self._started

    @property
    def finished(self) -> bool:
        return bool(self.events) and isinstance(self.events[-1], (AnswerEvent, RunFailed))

    async def follow(self) -> AsyncIterator[Event]:
        """Every event from the first, then each new one as it comes, until the Run ends."""
        sent = 0
        while True:
            changed = self._changed
            while sent < len(self.events):
                yield self.events[sent]
                sent += 1
            if self.finished:
                return
            await changed.wait()

    def _append(self, event: Event) -> None:
        self.events.append(event)
        self._changed.set()
        self._changed = asyncio.Event()
        if isinstance(event, RunStarted):
            self._started.set_result(event.run_id)

    def _ended(self, task: asyncio.Task) -> None:
        error = None if task.cancelled() else task.exception()
        if not self._started.done():
            self._started.set_exception(error or RuntimeError("the Run ended before it started"))
        elif not self.finished:
            # The Harness reports every couldn't-finish itself; this covers a crash outside it, so no stream hangs.
            detail = f"{type(error).__name__}: {error}" if error else "the Run was cancelled"
            self._append(RunFailed(t=self.events[-1].t, reason="harness_error", detail=detail))


def create_app(harness: Harness) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        # Fails the server's start, not the first Run, when a server is down or on another contract version.
        await harness.start()
        yield

    app = FastAPI(title="Business Survival Agent", lifespan=lifespan)
    runs: dict[str, _Run] = {}

    def get_run(run_id: str) -> _Run:
        if run_id not in runs:
            raise HTTPException(404, f"no Run {run_id}")
        return runs[run_id]

    @app.post("/runs", status_code=201)
    async def start_run(request: RunRequest) -> RunCreated:
        run = _Run()
        # Without a thread_id the Harness forgets the Run, so the thread_id in run_started could not be followed up.
        run_id = await run.start(harness, request.question, request.thread_id or uuid.uuid4().hex)
        runs[run_id] = run
        return RunCreated(run_id=run_id)

    @app.get("/runs/{run_id}/events")
    async def stream_events(run_id: str) -> StreamingResponse:
        run = get_run(run_id)

        async def sse() -> AsyncIterator[str]:
            i = 0
            async for event in run.follow():
                yield f"id: {i}\nevent: {event.type}\ndata: {event.model_dump_json()}\n\n"
                i += 1

        return StreamingResponse(sse(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})

    @app.get("/runs/{run_id}")
    async def run_events(run_id: str) -> list[dict]:
        """The events so far; the whole Run once it has ended."""
        return [event.model_dump(mode="json") for event in get_run(run_id).events]

    return app
