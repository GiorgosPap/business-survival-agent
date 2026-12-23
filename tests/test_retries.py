import asyncio
from datetime import date

import httpx
import ollama
import pytest

from fakes import (
    CAFE_SITE,
    ScriptedChatModel,
    StubServer,
    explanation,
    reply,
    resolve_location_result,
    score_openings_result,
    serve,
    tool_call,
    tool_error,
)
from harness import Config, Harness

AS_OF = date(2025, 6, 30)
SCORE_CAFE = {"openings": [{"location": CAFE_SITE, "category": "cafes"}]}
RESOLVE_CAFE = tool_call("resolve_location", {"address": "1200 N Milwaukee Ave"}, "c0")
QUESTION = "Would a café survive here?"


@pytest.fixture(autouse=True)
def cafe_address(chicago_data_mcp):
    chicago_data_mcp.reply("resolve_location", resolve_location_result())


def cites(result_id: str):
    return explanation(refs=[{"tool_result": result_id, "path": "/openings/0/p"}])


async def started_then_models_mcp_down(chicago_data_mcp, model) -> Harness:
    """A Harness that passed start-up, after which models-mcp stops answering."""
    async with serve(StubServer("models-mcp", ("score_openings",))) as models_mcp:
        servers = {"models-mcp": models_mcp.url, "chicago-data-mcp": chicago_data_mcp.url}
        harness = Harness(Config(servers=servers, model_factory=lambda _: model))
        await harness.start()
    return harness


@pytest.fixture
def waits(monkeypatch) -> list[float]:
    """Records the retry waits the harness asks for, without really waiting for them."""
    real_sleep = asyncio.sleep
    asked: list[float] = []

    async def sleep(seconds, *args, **kwargs):
        if seconds >= 1:
            asked.append(seconds)
            seconds = 0
        return await real_sleep(seconds, *args, **kwargs)

    monkeypatch.setattr(asyncio, "sleep", sleep)
    return asked


async def test_an_internal_error_is_retried_once_and_the_retry_gives_a_normal_answer(make_harness, models_mcp):
    models_mcp.reply("score_openings", tool_error("INTERNAL"), score_openings_result())
    model = ScriptedChatModel.of(RESOLVE_CAFE, tool_call("score_openings", SCORE_CAFE), reply(), cites("tr_03"))

    result = await make_harness(model).run(QUESTION, as_of=AS_OF)

    assert result.failure is None
    assert result.answer.prediction.p == 0.612
    assert len(models_mcp.calls_to("score_openings")) == 2
    _, failed, retry = result.tool_call_records
    assert (failed.id, failed.ok, failed.error_code, failed.retried) == ("tr_02", False, "INTERNAL", True)
    assert (retry.id, retry.ok, retry.retried) == ("tr_03", True, False)
    assert retry.args == failed.args == SCORE_CAFE
    assert "INTERNAL" not in model.seen_text


async def test_an_internal_error_twice_ends_the_run_as_tool_unavailable(make_harness, models_mcp):
    models_mcp.reply("score_openings", tool_error("INTERNAL"))
    model = ScriptedChatModel.of(RESOLVE_CAFE, tool_call("score_openings", SCORE_CAFE))

    result = await make_harness(model).run(QUESTION, as_of=AS_OF)

    assert result.answer is None
    assert result.failure.reason == "tool_unavailable"
    assert len(models_mcp.calls_to("score_openings")) == 2
    assert [(e.id, e.ok, e.error_code) for e in result.tool_call_records[1:]] == [
        ("tr_02", False, "INTERNAL"),
        ("tr_03", False, "INTERNAL"),
    ]
    assert len(model.calls) == 2


async def test_a_domain_error_is_passed_to_the_model_and_not_retried(make_harness, models_mcp):
    models_mcp.reply("score_openings", tool_error("OUTSIDE_CHICAGO"))
    model = ScriptedChatModel.of(RESOLVE_CAFE, tool_call("score_openings", SCORE_CAFE), reply(), explanation(kind="refusal"))

    result = await make_harness(model).run(QUESTION, as_of=AS_OF)

    assert len(models_mcp.calls_to("score_openings")) == 1
    _, entry = result.tool_call_records
    assert (entry.error_code, entry.retried) == ("OUTSIDE_CHICAGO", False)
    assert "OUTSIDE_CHICAGO" in model.seen_text


async def test_an_unreachable_server_is_retried_once_then_ends_the_run_as_tool_unavailable(chicago_data_mcp):
    model = ScriptedChatModel.of(RESOLVE_CAFE, tool_call("score_openings", SCORE_CAFE))
    harness = await started_then_models_mcp_down(chicago_data_mcp, model)

    result = await harness.run(QUESTION, as_of=AS_OF)

    assert result.answer is None
    assert result.failure.reason == "tool_unavailable"
    assert [(e.id, e.server, e.ok, e.retried) for e in result.tool_call_records] == [
        ("tr_01", "chicago-data-mcp", True, False),
        ("tr_02", "models-mcp", False, True),
        ("tr_03", "models-mcp", False, False),
    ]


@pytest.mark.parametrize(
    "glitch", [ollama.ResponseError("boom", 500), httpx.ReadTimeout("timed out")], ids=["5xx", "timeout"]
)
async def test_a_model_glitch_is_retried_after_2_s_and_the_retry_gives_a_normal_answer(
    make_harness, models_mcp, waits, glitch
):
    models_mcp.reply("score_openings", score_openings_result())
    model = ScriptedChatModel.of(glitch, RESOLVE_CAFE, tool_call("score_openings", SCORE_CAFE), reply(), cites("tr_02"))

    result = await make_harness(model).run(QUESTION, as_of=AS_OF)

    assert result.failure is None
    assert result.answer.kind == "prediction"
    assert waits == [2]


@pytest.mark.parametrize(
    "script",
    [
        (ollama.ResponseError("boom", 502), ollama.ResponseError("boom", 502)),
        (RESOLVE_CAFE, tool_call("score_openings", SCORE_CAFE), reply(), httpx.ReadTimeout("t"), httpx.ReadTimeout("t")),
    ],
    ids=["gather_facts-5xx", "write_answer-timeout"],
)
async def test_a_model_glitch_twice_ends_the_run_as_model_error(make_harness, models_mcp, waits, script):
    models_mcp.reply("score_openings", score_openings_result())

    result = await make_harness(ScriptedChatModel.of(*script)).run(QUESTION, as_of=AS_OF)

    assert result.answer is None
    assert result.failure.reason == "model_error"
    assert waits == [2]


async def test_a_retry_shows_as_a_failed_tool_result_then_a_new_tool_call(make_harness, models_mcp):
    models_mcp.reply("score_openings", tool_error("INTERNAL"), score_openings_result())
    model = ScriptedChatModel.of(RESOLVE_CAFE, tool_call("score_openings", SCORE_CAFE), reply(), cites("tr_03"))
    events = []

    await make_harness(model).run(QUESTION, as_of=AS_OF, on_event=events.append)

    tool_events = [(e.type, e.id) for e in events if e.type in ("tool_call", "tool_result")]
    assert tool_events == [
        ("tool_call", "tr_01"),
        ("tool_result", "tr_01"),
        ("tool_call", "tr_02"),
        ("tool_result", "tr_02"),
        ("tool_call", "tr_03"),
        ("tool_result", "tr_03"),
    ]
    _, first, second = [e for e in events if e.type == "tool_result"]
    assert first.error.code == "INTERNAL" and second.ok is not None


async def test_an_unreachable_server_twice_emits_failed_tool_results_then_run_failed(chicago_data_mcp):
    model = ScriptedChatModel.of(RESOLVE_CAFE, tool_call("score_openings", SCORE_CAFE))
    harness = await started_then_models_mcp_down(chicago_data_mcp, model)
    events = []

    await harness.run(QUESTION, as_of=AS_OF, on_event=events.append)

    assert [e.type for e in events if e.type != "phase"] == [
        "run_started",
        "tool_call",
        "tool_result",
        "tool_call",
        "tool_result",
        "tool_call",
        "tool_result",
        "run_failed",
    ]
    assert all(e.error.code == "INTERNAL" for e in events if e.type == "tool_result" and e.id != "tr_01")
    assert events[-1].reason == "tool_unavailable"


async def test_a_model_glitch_twice_emits_run_failed(make_harness, waits):
    model = ScriptedChatModel.of(ollama.ResponseError("boom", 503), ollama.ResponseError("boom", 503))
    events = []

    await make_harness(model).run(QUESTION, as_of=AS_OF, on_event=events.append)

    assert (events[-1].type, events[-1].reason) == ("run_failed", "model_error")
