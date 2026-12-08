"""The Runs API (#29): start a Run, stream its events over SSE, read them back."""

import asyncio
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from contracts import AnswerEvent, RunFailed, RunStarted
from harness import Harness


class RunRequest(BaseModel):
    question: str
    thread_id: str | None = None


class RunCreated(BaseModel):
    run_id: str


class _Run:
    """One Run's events so far, and a way to wait for the next one."""

    def __init__(self) -> None:
        self.events: list = []
        self._changed = asyncio.Event()
        self.task: asyncio.Task | None = None

    def append(self, event) -> None:
        self.events.append(event)
        self._changed.set()
        self._changed = asyncio.Event()

    @property
    def finished(self) -> bool:
        return bool(self.events) and isinstance(self.events[-1], (AnswerEvent, RunFailed))

    async def follow(self) -> AsyncIterator:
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
        started: asyncio.Future[str] = asyncio.get_running_loop().create_future()

        def on_event(event) -> None:
            run.append(event)
            if isinstance(event, RunStarted):
                runs[event.run_id] = run
                started.set_result(event.run_id)

        def on_done(task: asyncio.Task) -> None:
            if not started.done():
                started.set_exception(task.exception() or RuntimeError("the Run ended before it started"))

        # Without a thread_id the Harness forgets the Run, so the thread_id in run_started could not be followed up.
        thread_id = request.thread_id or uuid.uuid4().hex
        run.task = asyncio.create_task(harness.run(request.question, thread_id=thread_id, on_event=on_event))
        run.task.add_done_callback(on_done)
        return RunCreated(run_id=await started)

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
    async def saved_events(run_id: str) -> list[dict]:
        """The events so far; the whole Run once it has ended."""
        return [event.model_dump(mode="json") for event in get_run(run_id).events]

    return app
