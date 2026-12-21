import hashlib
import json
import re

import pytest

from agent import prompts
from contracts import TOOLS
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
)
from harness import Config, ContractMismatch, Harness

SCORE_CAFE = {"openings": [{"location": CAFE_SITE, "category": "cafes"}]}
ONE_RUN = (
    tool_call("resolve_location", {"address": "1200 N Milwaukee Ave"}, "c0"),
    tool_call("score_openings", SCORE_CAFE),
    reply(),
    explanation(refs=[{"tool_result": "tr_02", "path": "/openings/0/p"}]),
)


@pytest.fixture(autouse=True)
def cafe_address(chicago_data_mcp):
    chicago_data_mcp.reply("resolve_location", resolve_location_result())


def sha8(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:8]


async def test_start_up_refuses_a_server_built_from_another_contract(chicago_data_mcp):
    async with serve(StubServer("models-mcp", ("score_openings",), contract_version="9.9.9")) as old:
        servers = {"models-mcp": old.url, "chicago-data-mcp": chicago_data_mcp.url}
        harness = Harness(Config(servers=servers, model_factory=lambda _: ScriptedChatModel.of(*ONE_RUN)))

        with pytest.raises(ContractMismatch, match=r"models-mcp.*9\.9\.9"):
            await harness.start()


async def test_without_as_of_each_run_uses_the_latest_data_date_read_once_at_start_up(
    make_harness, models_mcp, chicago_data_mcp
):
    models_mcp.reply("score_openings", score_openings_result())
    harness = make_harness(ScriptedChatModel.of(*ONE_RUN, *ONE_RUN))
    await harness.start()

    first = await harness.run("Would a café survive here?")
    await harness.run("And a café here?")

    assert first.answer.as_of.isoformat() == "2025-03-31"
    assert [c.meta["query_context"]["as_of"] for c in models_mcp.calls] == ["2025-03-31", "2025-03-31"]
    assert chicago_data_mcp.data_date_reads == 1


async def test_the_result_names_the_prompt_hashes_and_the_model_per_role(make_harness, models_mcp):
    models_mcp.reply("score_openings", score_openings_result())

    result = await make_harness(ScriptedChatModel.of(*ONE_RUN)).run("Would a café survive here?")

    tool_set = json.dumps({name: t.description for name, t in TOOLS.items()}, sort_keys=True)
    assert result.prompt_hashes == {
        "tool_caller": sha8(prompts.TOOL_CALLER + prompts.PREDICTS + prompts.CANNOT_PREDICT),
        "final_answer": sha8(prompts.FINAL_ANSWER),
        "tools": sha8(tool_set),
    }
    assert all(re.fullmatch(r"[0-9a-f]{8}", h) for h in result.prompt_hashes.values())
    assert result.models == {"tool_caller": "ollama:qwen3.5:9b", "final_answer": "ollama:qwen3.5:9b"}


async def test_an_environment_variable_overrides_the_model_of_one_role(monkeypatch, stub_servers, models_mcp):
    monkeypatch.setenv("FINAL_ANSWER_MODEL", "anthropic:claude-haiku-4-5")
    models_mcp.reply("score_openings", score_openings_result())
    model = ScriptedChatModel.of(*ONE_RUN)
    asked = []

    def factory(role_model):
        asked.append(role_model.model)
        return model

    result = await Harness(Config(servers=stub_servers, model_factory=factory)).run("Would a café survive here?")

    assert result.models == {"tool_caller": "ollama:qwen3.5:9b", "final_answer": "anthropic:claude-haiku-4-5"}
    assert sorted(asked) == ["anthropic:claude-haiku-4-5", "ollama:qwen3.5:9b"]


async def test_an_ollama_override_keeps_the_role_reasoning_and_ollama_limits(monkeypatch, stub_servers, models_mcp):
    monkeypatch.setenv("TOOL_CALLER_MODEL", "ollama:llama3.2:3b")
    models_mcp.reply("score_openings", score_openings_result())
    model = ScriptedChatModel.of(*ONE_RUN)
    asked = {}

    def factory(role_model):
        asked[role_model.model] = dict(role_model.kwargs)
        return model

    await Harness(Config(servers=stub_servers, model_factory=factory)).run("Would a café survive here?")

    assert asked["ollama:llama3.2:3b"] == {"reasoning": False, "num_ctx": 32768, "num_predict": 4096}


def test_the_default_models_are_local_qwen_with_reasoning_only_for_the_final_answer():
    from harness.config import init_role_model

    config = Config()
    tool_caller = init_role_model(config.models["tool_caller"])
    final_answer = init_role_model(config.models["final_answer"])

    assert type(tool_caller).__name__ == "ChatOllama"
    assert (tool_caller.model, tool_caller.reasoning, final_answer.reasoning) == ("qwen3.5:9b", False, True)
    assert (final_answer.num_ctx, final_answer.num_predict) == (32768, 4096)


def test_server_urls_come_from_config_overridable_by_the_environment(monkeypatch):
    monkeypatch.setenv("MODELS_MCP_URL", "http://models.internal:9000/mcp")

    config = Config()

    assert config.servers["models-mcp"] == "http://models.internal:9000/mcp"
    assert set(config.servers) == {"chicago-data-mcp", "models-mcp"}
    assert config.routing["score_openings"] == "models-mcp"


def test_reasoning_for_the_final_answer_can_be_turned_off_by_the_environment(monkeypatch):
    monkeypatch.setenv("FINAL_ANSWER_REASONING", "false")

    assert Config().models["final_answer"].kwargs["reasoning"] is False
