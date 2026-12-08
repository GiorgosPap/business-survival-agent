from datetime import date

import pytest
from langchain_core.exceptions import OutputParserException

from fakes import CAFE_SITE, ScriptedChatModel, explanation, reply, resolve_location_result, tool_call
from harness.config import ROUTING

AS_OF = date(2025, 6, 30)
SCORE_CAFE = {"openings": [{"location": CAFE_SITE, "category": "cafes"}]}
RESOLVE_CAFE = tool_call("resolve_location", {"address": "1200 N Milwaukee Ave"}, "c0")
REF = {"tool_result": "tr_02", "path": "/openings/0/p"}


@pytest.fixture(autouse=True)
def cafe_address(chicago_data_mcp):
    chicago_data_mcp.reply("resolve_location", resolve_location_result())


async def run_collecting(harness):
    events = []
    result = await harness.run("Would a café survive here?", as_of=AS_OF, on_event=events.append)
    terminal = [e for e in events if e.type in ("answer", "run_failed")]
    assert [e.type for e in terminal] == ["run_failed"]
    assert events[-1] is terminal[0]
    assert terminal[0].reason == result.failure.reason
    return result


def prediction_script(final=None) -> ScriptedChatModel:
    return ScriptedChatModel.of(
        RESOLVE_CAFE, tool_call("score_openings", SCORE_CAFE), reply(), final or explanation(refs=[REF])
    )


async def test_an_error_payload_outside_the_contract_ends_the_run_as_harness_error(make_harness, models_mcp):
    models_mcp.reply("score_openings", {"code": "TEAPOT"})

    result = await run_collecting(make_harness(prediction_script()))

    assert result.failure.reason == "harness_error"


async def test_a_tool_with_no_route_ends_the_run_as_harness_error(make_harness, models_mcp):
    routing = {k: v for k, v in ROUTING.items() if k != "score_openings"}

    result = await run_collecting(make_harness(prediction_script(), routing=routing))

    assert result.failure.reason == "harness_error"
    assert models_mcp.calls == []


async def test_a_reply_that_is_not_json_ends_the_run_as_tool_unavailable_after_one_retry(make_harness, models_mcp):
    models_mcp.reply("score_openings", "<html>502 Bad Gateway</html>")

    result = await run_collecting(make_harness(prediction_script()))

    assert result.failure.reason == "tool_unavailable"
    assert len(models_mcp.calls_to("score_openings")) == 2


async def test_an_unexpected_exception_inside_the_graph_ends_the_run_as_harness_error(make_harness):
    events = []

    def on_event(event):
        if event.type == "phase":
            raise RuntimeError("listener bug")
        events.append(event)

    result = await make_harness(prediction_script()).run("Would a café survive here?", as_of=AS_OF, on_event=on_event)

    assert result.failure.reason == "harness_error"
    assert "RuntimeError: listener bug" in result.failure.detail[0]
    assert (events[-1].type, events[-1].reason) == ("run_failed", "harness_error")


async def test_a_result_of_an_unexpected_shape_ends_the_run_as_invalid_answer(make_harness, models_mcp):
    models_mcp.reply("score_openings", {"scores": [0.6]})

    result = await run_collecting(
        make_harness(prediction_script(explanation(refs=[{"tool_result": "tr_02", "path": "/scores/0"}])))
    )

    assert result.failure.reason == "invalid_answer"


async def test_a_card_that_does_not_build_ends_the_run_as_invalid_answer(make_harness, models_mcp):
    models_mcp.reply("score_openings", {"openings": [{"p": 0.6}], "too_close_to_call": []})

    result = await run_collecting(make_harness(prediction_script()))

    assert result.failure.reason == "invalid_answer"


async def test_a_explanation_the_parser_rejects_ends_the_run_as_invalid_answer(make_harness, models_mcp):
    models_mcp.reply("score_openings", {"openings": [{"p": 0.6}], "too_close_to_call": []})
    model = ScriptedChatModel.of(
        RESOLVE_CAFE, tool_call("score_openings", SCORE_CAFE), reply(), OutputParserException("not JSON")
    )

    result = await run_collecting(make_harness(model))

    assert result.failure.reason == "invalid_answer"
