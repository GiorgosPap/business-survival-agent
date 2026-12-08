import asyncio
import json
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


def prediction_turn(call_ids=("c1", "c2")) -> list:
    return [
        tool_call("resolve_location", {"address": "1200 N Milwaukee Ave"}, call_ids[0]),
        tool_call("score_openings", {"openings": [{"location": CAFE_SITE, "category": "cafes"}]}, call_ids[1]),
        reply(),
        explanation(refs=[REF]),
    ]


@pytest.fixture(autouse=True)
def cafe_servers(chicago_data_mcp, models_mcp):
    chicago_data_mcp.reply("resolve_location", resolve_location_result())
    models_mcp.reply("score_openings", score_openings_result(), score_openings_result())


@pytest.fixture
def make_client(make_harness):
    def make(*script) -> httpx.AsyncClient:
        app = create_app(make_harness(ScriptedChatModel.of(*script)))
        return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://api")

    return make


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
        posted = await client.post("/runs", json={"question": QUESTION})
        run_id = posted.json()["run_id"]
        stream = await client.get(f"/runs/{run_id}/events")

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


async def test_a_finished_run_reads_back_as_the_same_event_list(make_client):
    async with make_client(*prediction_turn()) as client:
        run_id = (await client.post("/runs", json={"question": QUESTION})).json()["run_id"]
        streamed = sse_events((await client.get(f"/runs/{run_id}/events")).text)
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
        first_id = (await client.post("/runs", json={"question": QUESTION})).json()["run_id"]
        first = sse_events((await client.get(f"/runs/{first_id}/events")).text)
        thread_id = first[0].thread_id
        second_id = (
            await client.post("/runs", json={"question": "What about a restaurant?", "thread_id": thread_id})
        ).json()["run_id"]
        second = sse_events((await client.get(f"/runs/{second_id}/events")).text)

    assert second_id != first_id
    assert second[0].thread_id == thread_id
    assert [e.tool for e in second if e.type == "tool_call"] == ["score_openings"]
    assert second[-1].type == "answer"
    assert len(chicago_data_mcp.calls) == 1


class DiesAfterStarting:
    """A Harness whose Run breaks after `run_started`, before it can send `answer` or `run_failed`."""

    async def start(self) -> None:
        pass

    async def run(self, question, *, thread_id, on_event):
        on_event(RunStarted(t=0, run_id="r1", thread_id=thread_id, question=question, as_of=date(2025, 3, 31)))
        await asyncio.sleep(0)
        raise RuntimeError("trace export blew up")


async def test_a_run_that_breaks_after_starting_still_ends_its_stream():
    app = create_app(DiesAfterStarting())
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://api") as client:
        run_id = (await client.post("/runs", json={"question": QUESTION})).json()["run_id"]
        events = sse_events((await asyncio.wait_for(client.get(f"/runs/{run_id}/events"), 5)).text)

    assert [e.type for e in events] == ["run_started", "run_failed"]
    assert events[-1].reason == "harness_error"


def test_the_committed_json_schemas_match_the_contracts():
    for name, schema in SCHEMAS.items():
        assert (SCHEMA_DIR / name).read_text() == render(schema), f"{name} is stale: run `uv run python -m api.schema`"


async def test_an_unknown_run_is_not_found(make_client):
    async with make_client() as client:
        assert (await client.get("/runs/nope")).status_code == 404
        assert (await client.get("/runs/nope/events")).status_code == 404
