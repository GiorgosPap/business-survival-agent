from datetime import date

import pytest
from pydantic import TypeAdapter

from contracts import Event
from fakes import (
    CAFE_SITE,
    UI_MARKER,
    UI_PIN_LAT,
    ScriptedChatModel,
    explanation,
    neighbourhood_result,
    reply,
    resolve_location_result,
    score_openings_result,
    tool_call,
    tool_error,
)

AS_OF = date(2025, 6, 30)
SCORE_CAFE = {"openings": [{"location": CAFE_SITE, "category": "cafes"}]}
RESOLVE_CAFE = tool_call("resolve_location", {"address": "1200 N Milwaukee Ave"}, "c0")
REF = {"tool_result": "tr_02", "path": "/openings/0/p"}


@pytest.fixture(autouse=True)
def cafe_address(chicago_data_mcp):
    chicago_data_mcp.reply("resolve_location", resolve_location_result())


def prediction_script(*final) -> ScriptedChatModel:
    return ScriptedChatModel.of(
        RESOLVE_CAFE, tool_call("score_openings", SCORE_CAFE), reply(), *(final or (explanation(refs=[REF]),))
    )


def score_result(events):
    [result] = [e for e in events if e.type == "tool_result" and e.id == "tr_02"]
    return result


async def run_collecting(harness, question="Would a café survive here?", **kwargs):
    events = []
    result = await harness.run(question, as_of=AS_OF, on_event=events.append, **kwargs)
    return result, events


async def test_a_prediction_run_reports_its_steps_in_order(make_harness, models_mcp):
    models_mcp.reply("score_openings", score_openings_result())

    result, events = await run_collecting(make_harness(prediction_script()))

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
    started = events[0]
    assert (started.run_id, started.thread_id, started.question, started.as_of) == (
        result.run_id,
        result.thread_id,
        "Would a café survive here?",
        AS_OF,
    )
    call = events[4]
    assert (call.id, call.server, call.tool, call.args) == ("tr_02", "models-mcp", "score_openings", SCORE_CAFE)
    assert events[-1].answer == result.answer.model_dump(mode="json")


async def test_tool_result_carries_the_ui_part_the_model_never_saw(make_harness, models_mcp):
    models_mcp.reply("score_openings", score_openings_result())
    model = prediction_script()

    _, events = await run_collecting(make_harness(model))

    result = score_result(events)
    assert result.ms >= 0 and result.error is None
    assert result.ok.ui["sites"][0]["lat"] == UI_PIN_LAT
    assert result.ok.result["openings"][0]["p"] == 0.612
    assert "ui" not in result.ok.result
    assert str(UI_PIN_LAT) not in model.seen_text


async def test_a_neighbourhood_call_goes_to_chicago_data_mcp_and_its_ui_part_stays_out_of_the_llm(
    make_harness, models_mcp, chicago_data_mcp
):
    chicago_data_mcp.reply("get_neighbourhood", neighbourhood_result())
    models_mcp.reply("score_openings", score_openings_result())
    model = ScriptedChatModel.of(
        RESOLVE_CAFE,
        tool_call("get_neighbourhood", {"location": CAFE_SITE, "category": "cafes"}, "c1"),
        tool_call("score_openings", SCORE_CAFE),
        reply(),
        explanation(refs=[{"tool_result": "tr_03", "path": "/openings/0/p"}]),
    )

    _, events = await run_collecting(make_harness(model))

    [call] = [e for e in events if e.type == "tool_call" and e.tool == "get_neighbourhood"]
    [result] = [e for e in events if e.type == "tool_result" and e.id == call.id]
    assert call.server == "chicago-data-mcp"
    assert result.ok.result["features"]["competition_150"] == 1
    assert result.ok.ui["recent_exits"][0]["name"] == UI_MARKER
    assert UI_MARKER not in model.seen_text


async def test_a_tool_error_reaches_the_stream_with_its_code(make_harness, models_mcp):
    models_mcp.reply("score_openings", tool_error("UNSUPPORTED_CATEGORY", hint="try cafes"))
    model = ScriptedChatModel.of(
        RESOLVE_CAFE, tool_call("score_openings", SCORE_CAFE), reply(), explanation(kind="refusal", refs=[])
    )

    _, events = await run_collecting(make_harness(model))

    result = score_result(events)
    assert result.ok is None
    assert (result.error.code, result.error.hint) == ("UNSUPPORTED_CATEGORY", "try cafes")


async def test_the_ui_part_of_a_tool_error_never_reaches_the_llm(make_harness, models_mcp):
    models_mcp.reply("score_openings", {**tool_error("UNSUPPORTED_CATEGORY"), "ui": {"name": UI_MARKER}})
    model = ScriptedChatModel.of(
        RESOLVE_CAFE, tool_call("score_openings", SCORE_CAFE), reply(), explanation(kind="refusal", refs=[])
    )

    await run_collecting(make_harness(model))

    assert "UNSUPPORTED_CATEGORY" in model.seen_text
    assert UI_MARKER not in model.seen_text


async def test_a_run_that_cannot_finish_ends_with_one_run_failed_and_no_answer(make_harness, models_mcp):
    models_mcp.reply("score_openings", score_openings_result())

    result, events = await run_collecting(make_harness(prediction_script(explanation(headline=" "))))

    terminal = [e for e in events if e.type in ("answer", "run_failed")]
    assert [e.type for e in terminal] == ["run_failed"]
    assert events[-1] is terminal[0]
    assert terminal[0].reason == "invalid_answer" == result.failure.reason


async def test_every_event_carries_a_never_decreasing_t(make_harness, models_mcp):
    models_mcp.reply("score_openings", score_openings_result())

    _, events = await run_collecting(make_harness(prediction_script()))

    ts = [e.t for e in events]
    assert ts[0] == 0
    assert ts == sorted(ts)


async def test_events_validate_as_the_contract_union(make_harness, models_mcp):
    models_mcp.reply("score_openings", score_openings_result())

    _, events = await run_collecting(make_harness(prediction_script()))

    adapter = TypeAdapter(list[Event])
    assert adapter.validate_json(adapter.dump_json(events)) == events
    assert all("mode" not in e.model_dump() for e in events)


async def test_a_run_without_on_event_still_returns_its_result(make_harness, models_mcp):
    models_mcp.reply("score_openings", score_openings_result())

    result = await make_harness(prediction_script()).run("Would a café survive here?", as_of=AS_OF, on_event=None)

    assert result.answer.kind == "prediction"
