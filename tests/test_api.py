import asyncio
import json
import uuid
from collections.abc import Awaitable, Callable
from datetime import date

import httpx
import pytest
from pydantic import TypeAdapter

from api import create_app
from api.schema import SCHEMA_DIR, SCHEMAS, render
from contracts import Event, RunStarted
from fakes import (
    CAFE_SITE,
    ScriptedChatModel,
    explanation,
    reply,
    resolve_location_result,
    score_openings_result,
    tool_call,
)

QUESTION = "Would a café survive at 1200 N Milwaukee Ave?"
REF = {"tool_result": "tr_02", "path": "/openings/0/p"}
EVENTS = TypeAdapter(list[Event])


def prediction_turn() -> list:
    return [
        tool_call("resolve_location", {"address": "1200 N Milwaukee Ave"}, "c1"),
        tool_call("score_openings", {"openings": [{"location": CAFE_SITE, "category": "cafes"}]}, "c2"),
        reply(),
        explanation(refs=[REF]),
    ]


@pytest.fixture(autouse=True)
def cafe_servers(chicago_data_mcp, models_mcp):
    chicago_data_mcp.reply("resolve_location", resolve_location_result())
    models_mcp.reply("score_openings", score_openings_result(), score_openings_result())


def client_for(harness) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(harness)), base_url="http://api")


@pytest.fixture
def make_client(make_harness):
    return lambda *script: client_for(make_harness(ScriptedChatModel.of(*script)))


async def post_run(client: httpx.AsyncClient, question: str = QUESTION, thread_id: str | None = None) -> str:
    posted = await client.post("/runs", json={"question": question, "thread_id": thread_id})
    assert posted.status_code == 201, posted.text
    return posted.json()["run_id"]


async def read_stream(client: httpx.AsyncClient, run_id: str, **headers: str) -> httpx.Response:
    return await asyncio.wait_for(client.get(f"/runs/{run_id}/events", headers=headers), 5)


def sse_events(body: str) -> list:
    data = [
        json.loads(line.removeprefix("data: "))
        for block in body.strip().split("\n\n")
        for line in block.splitlines()
        if line.startswith("data: ")
    ]
    return EVENTS.validate_python(data)


async def test_a_posted_run_streams_its_events_in_order(make_client):
    async with make_client(*prediction_turn()) as client:
        run_id = await post_run(client)
        stream = await read_stream(client, run_id)

    assert stream.headers["content-type"].startswith("text/event-stream")
    events = sse_events(stream.text)
    assert [(e.type, getattr(e, "phase", None)) for e in events] == [
        ("run_started", None),
        ("phase", "planning"),
        ("tool_call", None),
        ("tool_result", None),
        ("tool_call", None),
        ("tool_result", None),
        ("phase", "writing"),
        ("phase", "checking"),
        ("answer", None),
    ]
    assert (events[0].run_id, events[0].question) == (run_id, QUESTION)
    assert events[-1].answer["kind"] == "prediction"


async def test_a_reconnect_resumes_after_the_last_event_it_saw(make_client):
    async with make_client(*prediction_turn()) as client:
        run_id = await post_run(client)
        whole = sse_events((await read_stream(client, run_id)).text)
        resumed = sse_events((await read_stream(client, run_id, **{"Last-Event-ID": "5"})).text)
        after_the_end = await read_stream(client, run_id, **{"Last-Event-ID": str(len(whole) - 1)})

    assert resumed == whole[6:]
    # 204 is how SSE tells EventSource to stop reconnecting.
    assert after_the_end.status_code == 204


async def test_a_finished_run_reads_back_as_the_same_event_list(make_client):
    async with make_client(*prediction_turn()) as client:
        run_id = await post_run(client)
        streamed = sse_events((await read_stream(client, run_id)).text)
        saved = await client.get(f"/runs/{run_id}")

    assert saved.status_code == 200
    assert EVENTS.validate_python(saved.json()) == streamed


async def test_a_follow_up_with_the_reported_thread_id_continues_the_conversation(make_client, chicago_data_mcp):
    follow_up = [
        tool_call("score_openings", {"openings": [{"location": CAFE_SITE, "category": "restaurants"}]}, "c3"),
        reply(),
        explanation(refs=[{"tool_result": "tr_03", "path": "/openings/0/p"}]),
    ]
    async with make_client(*prediction_turn(), *follow_up) as client:
        first_id = await post_run(client)
        first = sse_events((await read_stream(client, first_id)).text)
        thread_id = first[0].thread_id
        second_id = await post_run(client, "What about a restaurant?", thread_id)
        second = sse_events((await read_stream(client, second_id)).text)

    assert second_id != first_id
    assert second[0].thread_id == thread_id
    assert [e.tool for e in second if e.type == "tool_call"] == ["score_openings"]
    assert second[-1].type == "answer"
    assert len(chicago_data_mcp.calls) == 1


class StartsThen:
    """A Harness whose Run sends `run_started`, then does `then()` and nothing else."""

    def __init__(self, then: Callable[[], Awaitable[None]]) -> None:
        self._then = then

    async def start(self) -> None:
        pass

    async def run(self, question, *, thread_id, on_event):
        run_id = uuid.uuid4().hex
        on_event(RunStarted(t=0, run_id=run_id, thread_id=thread_id, question=question, as_of=date(2025, 3, 31)))
        await self._then()


async def test_a_run_that_breaks_after_starting_still_ends_its_stream():
    async def crash() -> None:
        raise RuntimeError("trace export blew up")

    async with client_for(StartsThen(crash)) as client:
        events = sse_events((await read_stream(client, await post_run(client))).text)

    assert [e.type for e in events] == ["run_started", "run_failed"]
    assert (events[-1].reason, events[-1].detail) == ("harness_error", ["RuntimeError: trace export blew up"])


async def test_a_conversation_runs_one_question_at_a_time():
    release = asyncio.Event()
    async with client_for(StartsThen(release.wait)) as client:
        await post_run(client, thread_id="t1")
        busy = await client.post("/runs", json={"question": "And a bakery?", "thread_id": "t1"})
        other_thread = await client.post("/runs", json={"question": "And a bakery?", "thread_id": "t2"})
        release.set()

    assert busy.status_code == 409
    assert other_thread.status_code == 201


def test_the_committed_json_schemas_match_the_contracts():
    for name, schema in SCHEMAS.items():
        assert (SCHEMA_DIR / name).read_text() == render(schema), f"{name} is stale: run `uv run python -m api.schema`"


async def test_an_unknown_run_is_not_found(make_client):
    async with make_client() as client:
        assert (await client.get("/runs/nope")).status_code == 404
        assert (await client.get("/runs/nope/events")).status_code == 404
