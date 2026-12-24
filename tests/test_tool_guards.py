import json
from datetime import date

import pytest
from langchain_core.messages import AIMessage

from fakes import (
    CAFE_SITE,
    ScriptedChatModel,
    explanation,
    reply,
    resolve_location_result,
    score_openings_result,
    scored_planned_opening,
    tool_call,
    tool_error,
)

AS_OF = date(2025, 6, 30)
QUESTION = "Would a café survive at 1200 N Milwaukee Ave?"
SCORE_CAFE = {"openings": [{"location": CAFE_SITE, "category": "cafes"}]}
REFUSAL = explanation(
    kind="refusal", headline="I could not score that site", refs=[], claims=[], refusal_reason="out_of_scope"
)


def tool_messages(model: ScriptedChatModel) -> list[dict]:
    """The tool results the model was shown, in order, as parsed JSON."""
    last = model.calls[-1]["messages"]
    return [json.loads(m["content"]) for m in last if m["type"] == "tool"]


async def test_an_h3_id_no_earlier_result_returned_is_rejected_without_calling_the_server(
    make_harness, models_mcp
):
    model = ScriptedChatModel.of(tool_call("score_openings", SCORE_CAFE), reply(), REFUSAL)

    result = await make_harness(model).run(QUESTION, as_of=AS_OF)

    assert models_mcp.calls == []
    [shown] = tool_messages(model)
    assert shown["error"]["code"] == "INVALID_ARGUMENT"
    assert CAFE_SITE in shown["error"]["hint"]
    [entry] = result.tool_call_records
    assert (entry.tool, entry.ok, entry.error_code) == ("score_openings", False, "INVALID_ARGUMENT")


async def test_an_h3_id_in_the_question_can_be_scored_without_resolving_an_address(make_harness, models_mcp):
    models_mcp.reply("score_openings", score_openings_result())
    model = ScriptedChatModel.of(tool_call("score_openings", SCORE_CAFE), reply(), explanation())

    result = await make_harness(model).run(f"Will a café at {CAFE_SITE} opening 2025-06 survive?", as_of=AS_OF)

    assert result.failure is None
    assert result.answer.prediction.location == CAFE_SITE


async def test_an_unknown_tool_is_rejected_with_a_hint_naming_the_real_tools(make_harness):
    model = ScriptedChatModel.of(tool_call("predict_survival", {"site": "x"}), reply(), REFUSAL)

    result = await make_harness(model).run(QUESTION, as_of=AS_OF)

    [shown] = tool_messages(model)
    assert shown["error"]["code"] == "INVALID_ARGUMENT"
    assert "score_openings" in shown["error"]["hint"]
    [entry] = result.tool_call_records
    assert (entry.server, entry.ok, entry.error_code) == ("harness", False, "INVALID_ARGUMENT")


async def test_arguments_that_break_the_contract_are_rejected_without_calling_the_server(
    make_harness, chicago_data_mcp
):
    model = ScriptedChatModel.of(tool_call("resolve_location", {"street": "1200 N Milwaukee"}), reply(), REFUSAL)

    await make_harness(model).run(QUESTION, as_of=AS_OF)

    assert chicago_data_mcp.calls == []
    [shown] = tool_messages(model)
    assert shown["error"]["code"] == "INVALID_ARGUMENT"
    assert "address" in {f["field"] for f in shown["error"]["fields"]}


async def test_a_second_invalid_argument_for_the_same_tool_ends_the_run_as_model_error(make_harness, models_mcp):
    model = ScriptedChatModel.of(
        tool_call("score_openings", SCORE_CAFE, "c1"), tool_call("score_openings", SCORE_CAFE, "c2")
    )

    events = []

    result = await make_harness(model).run(QUESTION, as_of=AS_OF, on_event=events.append)

    assert result.answer is None
    assert result.failure.reason == "model_error"
    assert (events[-1].type, events[-1].reason) == ("run_failed", "model_error")
    assert any("score_openings" in d for d in result.failure.detail)
    assert [e.error_code for e in result.tool_call_records] == ["INVALID_ARGUMENT", "INVALID_ARGUMENT"]
    assert len(model.calls) == 2


@pytest.mark.parametrize(
    "code",
    ["OUTSIDE_CHICAGO", "ADDRESS_NOT_FOUND", "AREA_NOT_RECOGNISED", "UNSUPPORTED_CATEGORY", "NO_MATCH", "AMBIGUOUS_MATCH"],
)
async def test_a_domain_code_reaches_the_llm_unchanged_and_is_not_retried(make_harness, chicago_data_mcp, code):
    sent = tool_error(code, "Evanston is not in Chicago", hint="Ask for a Chicago address.")
    chicago_data_mcp.reply("resolve_location", sent)
    model = ScriptedChatModel.of(tool_call("resolve_location", {"address": "1 Main St, Evanston"}), reply(), REFUSAL)

    result = await make_harness(model).run(QUESTION, as_of=AS_OF)

    assert len(chicago_data_mcp.calls) == 1
    [shown] = tool_messages(model)
    assert shown["error"] == sent
    assert result.failure is None and result.answer.kind == "refusal"


async def test_a_server_sent_invalid_argument_reaches_the_llm_with_its_hint(make_harness, chicago_data_mcp):
    sent = tool_error("INVALID_ARGUMENT", "as_of is after the latest loaded data", hint="Use an earlier as_of.")
    chicago_data_mcp.reply("resolve_location", sent)
    model = ScriptedChatModel.of(tool_call("resolve_location", {"address": "1200 N Milwaukee Ave"}), reply(), REFUSAL)

    result = await make_harness(model).run(QUESTION, as_of=AS_OF)

    [shown] = tool_messages(model)
    assert shown["error"] == sent
    [entry] = result.tool_call_records
    assert (entry.server, entry.error_code) == ("chicago-data-mcp", "INVALID_ARGUMENT")


async def test_several_tool_calls_in_one_message_run_one_by_one_in_order(make_harness, chicago_data_mcp, models_mcp):
    chicago_data_mcp.reply("resolve_location", resolve_location_result())
    models_mcp.reply("score_openings", score_openings_result(scored_planned_opening()))
    both = AIMessage(
        content="",
        tool_calls=[
            {"id": "c1", "name": "resolve_location", "args": {"address": "1200 N Milwaukee Ave"}},
            {"id": "c2", "name": "score_openings", "args": SCORE_CAFE},
        ],
    )
    model = ScriptedChatModel.of(both, reply(), explanation(refs=[{"tool_result": "tr_02", "path": "/openings/0/p"}]))

    result = await make_harness(model).run(QUESTION, as_of=AS_OF)

    assert [(e.id, e.tool, e.ok) for e in result.tool_call_records] == [
        ("tr_01", "resolve_location", True),
        ("tr_02", "score_openings", True),
    ]
    assert len(models_mcp.calls) == 1
