import json
import threading
from datetime import date
from types import SimpleNamespace

import pytest

from fakes import (
    CAFE_SITE,
    UI_PIN_LAT,
    ScriptedChatModel,
    explanation,
    reply,
    resolve_location_result,
    score_openings_result,
    tool_call,
)

AS_OF = date(2025, 6, 30)
SCORE_CAFE = {"openings": [{"location": CAFE_SITE, "category": "cafes"}]}
NODES = {"bind_context", "gather_facts", "tools", "write_answer", "validate", "assemble"}
REF = {"tool_result": "tr_02", "path": "/openings/0/p"}


@pytest.fixture(autouse=True)
def cafe_address(chicago_data_mcp):
    chicago_data_mcp.reply("resolve_location", resolve_location_result())


def prediction_script(*final) -> ScriptedChatModel:
    return ScriptedChatModel.of(
        tool_call("resolve_location", {"address": "1200 N Milwaukee Ave"}, "c0"),
        tool_call("score_openings", SCORE_CAFE),
        reply(),
        *(final or (explanation(refs=[REF]),)),
    )


def kind(span) -> str:
    return span.attributes.get("langfuse.observation.type")


def trace_metadata(spans) -> dict:
    prefix = "langfuse.trace.metadata."
    return {k.removeprefix(prefix): json.loads(v) for s in spans for k, v in s.attributes.items() if k.startswith(prefix)}


async def test_a_run_is_one_trace_with_a_span_per_node_llm_call_and_tool_call(make_harness, models_mcp, langfuse):
    models_mcp.reply("score_openings", score_openings_result())

    result = await make_harness(prediction_script(), langfuse=langfuse.client).run(
        "Would a café survive here?", as_of=AS_OF
    )

    spans = langfuse.spans()
    assert {f"{s.context.trace_id:032x}" for s in spans} == {result.trace_id}
    assert NODES <= {s.name for s in spans}
    assert len([s for s in spans if kind(s) == "generation"]) == 4
    assert [s.name for s in spans if kind(s) == "tool"] == ["resolve_location", "score_openings"]


async def test_a_tool_span_logs_the_decoded_lat_lng_of_h3_ids_and_the_ui_part(make_harness, models_mcp, langfuse):
    models_mcp.reply("score_openings", score_openings_result())

    await make_harness(prediction_script(), langfuse=langfuse.client).run("Would a café survive here?", as_of=AS_OF)

    [tool] = [s for s in langfuse.spans() if s.name == "score_openings"]
    latlng = json.loads(tool.attributes["langfuse.observation.metadata.h3_latlng"])
    assert latlng[CAFE_SITE] == pytest.approx([41.8729, -87.6487], abs=1e-4)
    assert str(UI_PIN_LAT) in tool.attributes["langfuse.observation.metadata.ui"]
    assert str(UI_PIN_LAT) not in tool.attributes["langfuse.observation.output"]


async def test_the_trace_metadata_says_what_produced_the_run_and_how_it_ended(make_harness, models_mcp, langfuse):
    models_mcp.reply("score_openings", score_openings_result())

    result = await make_harness(prediction_script(), langfuse=langfuse.client).run(
        "Would a café survive here?", as_of=AS_OF
    )

    meta = trace_metadata(langfuse.spans())
    assert (meta["run_id"], meta["thread_id"], meta["as_of"]) == (result.run_id, result.thread_id, "2025-06-30")
    assert (meta["app_env"], meta["prompt_versions"]) == ("local", {"gather_facts": 1, "write_answer": 1})
    assert meta["prompt_hashes"] == result.prompt_hashes
    assert meta["models"] == {"gather_facts": "ollama:qwen3.5:9b", "write_answer": "ollama:qwen3.5:9b"}
    assert meta["usage"] == result.usage.model_dump()
    assert (meta["usage"]["tool_calls"], meta["usage"]["tokens"], meta["usage"]["cost_usd"]) == (2, 60, 0.0)
    assert meta["outcome"] == "prediction"


async def test_a_couldnt_finish_run_names_its_failure_reason_as_the_outcome(make_harness, models_mcp, langfuse):
    models_mcp.reply("score_openings", score_openings_result())

    await make_harness(prediction_script(explanation(headline=" ")), langfuse=langfuse.client).run(
        "Would a café survive here?", as_of=AS_OF
    )

    assert trace_metadata(langfuse.spans())["outcome"] == "invalid_answer"


async def test_with_tracing_off_a_run_still_answers_with_no_trace_id(make_harness, models_mcp):
    models_mcp.reply("score_openings", score_openings_result())

    result = await make_harness(prediction_script()).run("Would a café survive here?", as_of=AS_OF)

    assert result.answer is not None
    assert result.trace_id is None


def attribute(span, name):
    return span.attributes.get(f"langfuse.observation.{name}")


async def test_a_tool_span_sits_under_the_tools_step_and_names_its_result_and_server(make_harness, models_mcp, langfuse):
    models_mcp.reply("score_openings", score_openings_result())

    await make_harness(prediction_script(), langfuse=langfuse.client).run("Would a café survive here?", as_of=AS_OF)

    spans = langfuse.spans()
    names = {s.context.span_id: s.name for s in spans}
    called = [s for s in spans if kind(s) == "tool"]
    assert [names[s.parent.span_id] for s in called] == ["tools", "tools"]
    assert [json.loads(attribute(s, "metadata.tool_result")) for s in called] == ["tr_01", "tr_02"]
    assert [json.loads(attribute(s, "metadata.server")) for s in called] == ["chicago-data-mcp", "models-mcp"]


async def test_fastmcps_own_client_spans_are_left_out(langfuse):
    provider = langfuse.client._resources.tracer_provider
    for scope in ("fastmcp", "openinference.instrumentation.demo"):
        with provider.get_tracer(scope).start_as_current_span(scope, attributes={"gen_ai.operation.name": "execute_tool"}):
            pass

    assert [s.name for s in langfuse.spans()] == ["openinference.instrumentation.demo"]


async def test_an_llm_call_is_named_after_its_step_not_its_model_class(make_harness, models_mcp, langfuse):
    models_mcp.reply("score_openings", score_openings_result())

    await make_harness(prediction_script(), langfuse=langfuse.client).run("Would a café survive here?", as_of=AS_OF)

    spans = langfuse.spans()
    assert [s.name for s in spans if kind(s) == "generation"] == ["gather-facts"] * 3 + ["write-answer"]
    assert "ScriptedChatModel" not in {s.name for s in spans}


async def test_the_root_span_reads_as_text_and_keeps_the_full_answer_in_metadata(make_harness, models_mcp, langfuse):
    models_mcp.reply("score_openings", score_openings_result())

    result = await make_harness(prediction_script(), langfuse=langfuse.client).run(
        "Would a café survive here?", as_of=AS_OF
    )

    [root] = [s for s in langfuse.spans() if s.parent is None]
    assert attribute(root, "output") == "Likely to survive\n- The model gives 61%."
    assert json.loads(attribute(root, "metadata.result"))["answer"] == result.answer.model_dump(mode="json")
    assert attribute(root, "level") != "ERROR"


async def test_a_couldnt_finish_run_is_an_error_on_the_root_span(make_harness, langfuse):
    model = ScriptedChatModel.of(RuntimeError("model is gone"))

    await make_harness(model, langfuse=langfuse.client).run("Would a café survive here?", as_of=AS_OF)

    [root] = [s for s in langfuse.spans() if s.parent is None]
    assert attribute(root, "level") == "ERROR"
    assert attribute(root, "status_message") == "model_error: RuntimeError: model is gone"
    assert trace_metadata([root])["outcome"] == "model_error"


async def test_traces_are_sent_off_the_event_loop(make_harness, models_mcp, langfuse, monkeypatch):
    models_mcp.reply("score_openings", score_openings_result())
    threads = []
    monkeypatch.setattr(langfuse.client, "flush", lambda: threads.append(threading.current_thread()))

    await make_harness(prediction_script(), langfuse=langfuse.client).run("Would a café survive here?", as_of=AS_OF)

    assert threads and threading.main_thread() not in threads


async def test_two_runs_in_one_task_are_two_traces_with_their_own_outcome(make_harness, langfuse):
    model = ScriptedChatModel.of(RuntimeError("first"), RuntimeError("second"))
    harness = make_harness(model, langfuse=langfuse.client)

    results = [await harness.run("Would a café survive here?", as_of=AS_OF) for _ in range(2)]

    roots = [s for s in langfuse.spans() if s.parent is None]
    assert [f"{s.context.trace_id:032x}" for s in roots] == [r.trace_id for r in results]
    assert [trace_metadata([s])["run_id"] for s in roots] == [r.run_id for r in results]


def answer_event(events):
    [answer] = [e for e in events if e.type == "answer"]
    return answer


async def test_the_answer_event_links_to_the_runs_trace_in_langfuse(make_harness, models_mcp, langfuse, monkeypatch):
    models_mcp.reply("score_openings", score_openings_result())
    monkeypatch.setattr(langfuse.client.api.projects, "get", lambda: SimpleNamespace(data=[SimpleNamespace(id="proj_1")]))
    events = []

    result = await make_harness(prediction_script(), langfuse=langfuse.client).run(
        "Would a café survive here?", as_of=AS_OF, on_event=events.append
    )

    assert answer_event(events).trace_url == f"http://127.0.0.1:1/project/proj_1/traces/{result.trace_id}"


async def test_with_no_reachable_langfuse_the_run_still_answers_with_no_trace_link(make_harness, models_mcp, langfuse):
    models_mcp.reply("score_openings", score_openings_result())
    events = []

    result = await make_harness(prediction_script(), langfuse=langfuse.client).run(
        "Would a café survive here?", as_of=AS_OF, on_event=events.append
    )

    assert result.answer is not None
    assert answer_event(events).trace_url is None


async def test_with_tracing_off_the_answer_event_has_no_trace_link(make_harness, models_mcp):
    models_mcp.reply("score_openings", score_openings_result())
    events = []

    await make_harness(prediction_script()).run("Would a café survive here?", as_of=AS_OF, on_event=events.append)

    assert answer_event(events).trace_url is None
