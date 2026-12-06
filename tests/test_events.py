from datetime import date

from pydantic import TypeAdapter

from contracts import Event
from fakes import UI_MARKER, ScriptedChatModel, narrative, reply, score_openings_result, tool_call, tool_error

AS_OF = date(2025, 6, 30)
SCORE_CAFE = {"openings": [{"location": "8f2664c1a4d1a1a", "category": "cafes"}]}


def prediction_script(*final) -> ScriptedChatModel:
    return ScriptedChatModel.of(tool_call("score_openings", SCORE_CAFE), reply(), *(final or (narrative(),)))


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
    call = events[2]
    assert (call.id, call.server, call.tool, call.args) == ("tr_01", "models-mcp", "score_openings", SCORE_CAFE)
    assert events[-1].answer == result.answer.model_dump(mode="json")


async def test_tool_result_carries_the_ui_part_the_model_never_saw(make_harness, models_mcp):
    models_mcp.reply("score_openings", score_openings_result())
    model = prediction_script()

    _, events = await run_collecting(make_harness(model))

    [result] = [e for e in events if e.type == "tool_result"]
    assert result.id == "tr_01" and result.ms >= 0 and result.error is None
    assert result.ok.ui["sites"][0]["name"] == UI_MARKER
    assert result.ok.result["openings"][0]["p"] == 0.612
    assert "ui" not in result.ok.result
    assert UI_MARKER not in model.seen_text


async def test_a_tool_error_reaches_the_stream_with_its_code(make_harness, models_mcp):
    models_mcp.reply("score_openings", tool_error("UNSUPPORTED_CATEGORY", hint="try cafes"))
    model = ScriptedChatModel.of(
        tool_call("score_openings", SCORE_CAFE), reply(), narrative(kind="refusal", refs=[])
    )

    _, events = await run_collecting(make_harness(model))

    [result] = [e for e in events if e.type == "tool_result"]
    assert result.ok is None
    assert (result.error.code, result.error.hint) == ("UNSUPPORTED_CATEGORY", "try cafes")


async def test_a_run_that_cannot_finish_ends_with_one_run_failed_and_no_answer(make_harness, models_mcp):
    models_mcp.reply("score_openings", score_openings_result())

    result, events = await run_collecting(make_harness(prediction_script(narrative(headline=" "))))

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
