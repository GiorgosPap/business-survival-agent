import re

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
)
from harness import Config, ContractMismatch, Harness, Limits
from harness import config as config_module
from harness.config import Environment, RoleModel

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

    assert set(result.prompt_hashes) == {"gather_facts", "write_answer", "tools"}
    assert all(re.fullmatch(r"[0-9a-f]{8}", h) for h in result.prompt_hashes.values())
    assert result.models == {"gather_facts": "ollama:qwen3.5:9b", "write_answer": "ollama:qwen3.5:9b"}


async def test_an_environment_variable_overrides_the_model_of_one_role(monkeypatch, stub_servers, models_mcp):
    monkeypatch.setenv("WRITE_ANSWER_MODEL", "anthropic:claude-haiku-5-5")
    models_mcp.reply("score_openings", score_openings_result())
    model = ScriptedChatModel.of(*ONE_RUN)
    asked = []

    def factory(role_model):
        asked.append(role_model.model)
        return model

    result = await Harness(Config(servers=stub_servers, model_factory=factory)).run("Would a café survive here?")

    assert result.models == {"gather_facts": "ollama:qwen3.5:9b", "write_answer": "anthropic:claude-haiku-5-5"}
    assert sorted(asked) == ["anthropic:claude-haiku-5-5", "ollama:qwen3.5:9b"]


async def test_an_ollama_override_keeps_the_role_reasoning_and_ollama_limits(monkeypatch, stub_servers, models_mcp):
    monkeypatch.setenv("GATHER_FACTS_MODEL", "ollama:llama3.2:3b")
    models_mcp.reply("score_openings", score_openings_result())
    model = ScriptedChatModel.of(*ONE_RUN)
    asked = {}

    def factory(role_model):
        asked[role_model.model] = dict(role_model.kwargs)
        return model

    await Harness(Config(servers=stub_servers, model_factory=factory)).run("Would a café survive here?")

    assert asked["ollama:llama3.2:3b"] == {"reasoning": False, "num_ctx": 32768, "num_predict": 4096}


def test_the_default_models_are_local_qwen_with_reasoning_only_for_write_answer():
    from harness.config import init_role_model

    config = Config()
    gather_facts = init_role_model(config.models["gather_facts"])
    write_answer = init_role_model(config.models["write_answer"])

    assert type(gather_facts).__name__ == "ChatOllama"
    assert (gather_facts.model, gather_facts.reasoning, write_answer.reasoning) == ("qwen3.5:9b", False, True)
    assert (write_answer.num_ctx, write_answer.num_predict) == (32768, 4096)


def test_server_urls_come_from_config_overridable_by_the_environment(monkeypatch):
    monkeypatch.setenv("MODELS_MCP_URL", "http://models.internal:9000/mcp")

    config = Config()

    assert config.servers["models-mcp"] == "http://models.internal:9000/mcp"
    assert set(config.servers) == {"chicago-data-mcp", "models-mcp"}
    assert config.routing["score_openings"] == "models-mcp"


def test_reasoning_for_write_answer_can_be_turned_off_by_the_environment(monkeypatch):
    monkeypatch.setenv("WRITE_ANSWER_REASONING", "false")

    assert Config().models["write_answer"].kwargs["reasoning"] is False


@pytest.mark.parametrize(
    ("variable", "value", "problem"),
    [
        ("APP_ENV", "staging", "local, e2e, prod"),
        ("GATHER_FACTS_PROMPT_VERSION", "v2", "gather_facts_prompt_version"),
        ("WRITE_ANSWER_REASONING", "flase", "write_answer_reasoning"),
    ],
)
def test_a_wrong_variable_stops_the_config(monkeypatch, variable, value, problem):
    monkeypatch.setenv(variable, value)

    with pytest.raises(ValueError, match=problem):
        Config()


def test_a_hosted_model_with_no_price_stops_the_config(monkeypatch):
    monkeypatch.setenv("WRITE_ANSWER_MODEL", "openai:gpt-unpriced")

    with pytest.raises(ValueError, match="no price for 'openai:gpt-unpriced'"):
        Config()


@pytest.mark.parametrize(
    ("model", "client"),
    [("anthropic:claude-haiku-5-5", "ChatAnthropic"), ("openai:gpt-6-luna", "ChatOpenAI")],
)
def test_a_hosted_model_is_built_from_its_name_and_api_key(monkeypatch, model, client):
    from harness.config import init_role_model

    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    monkeypatch.setenv("WRITE_ANSWER_MODEL", model)

    assert type(init_role_model(Config().models["write_answer"])).__name__ == client


def test_an_empty_variable_counts_as_not_set(monkeypatch):
    defaults = Config()
    for variable in ("APP_ENV", "GATHER_FACTS_PROMPT_VERSION", "WRITE_ANSWER_MODEL", "WRITE_ANSWER_REASONING"):
        monkeypatch.setenv(variable, "")

    assert Config() == defaults


def test_code_beats_a_variable_which_beats_the_environment_which_beats_the_default(monkeypatch):
    small = RoleModel("ollama:small")
    e2e = Environment(
        prompt_versions={"gather_facts": 1, "write_answer": 1}, models={"gather_facts": small}, limits=Limits(tool_calls=3)
    )
    monkeypatch.setattr(config_module, "ENVIRONMENTS", {"e2e": e2e})
    monkeypatch.setenv("APP_ENV", "e2e")
    default_writer = "ollama:qwen3.5:9b"

    config = Config()
    assert (config.models["gather_facts"], config.models["write_answer"].model) == (small, default_writer)
    assert config.limits.tool_calls == 3

    monkeypatch.setenv("GATHER_FACTS_MODEL", "ollama:from-variable")
    assert Config().models["gather_facts"].model == "ollama:from-variable"

    in_code = {"gather_facts": RoleModel("ollama:from-code"), "write_answer": small}
    assert Config(models=in_code).models == in_code


@pytest.mark.parametrize(
    ("in_environment", "variables", "expected"),
    [
        (
            RoleModel("ollama:small", {"reasoning": False, "num_ctx": 8192}),
            {"WRITE_ANSWER_MODEL": "ollama:other"},
            RoleModel("ollama:other", {"reasoning": False, "num_ctx": 8192}),
        ),
        (
            RoleModel("ollama:small"),
            {"WRITE_ANSWER_REASONING": "false"},
            RoleModel("ollama:small", {"reasoning": False}),
        ),
        (
            RoleModel("ollama:small", {"num_ctx": 8192}),
            {"WRITE_ANSWER_MODEL": "openai:gpt-6-luna", "WRITE_ANSWER_REASONING": "false"},
            RoleModel("openai:gpt-6-luna"),
        ),
        (
            RoleModel("openai:gpt-6-luna", {"max_tokens": 100}),
            {"WRITE_ANSWER_MODEL": "ollama:other"},
            RoleModel("ollama:other", {"reasoning": True, "num_ctx": 32768, "num_predict": 4096}),
        ),
    ],
    ids=["model-keeps-options", "reasoning-is-added", "hosted-gets-no-ollama-options", "hosted-to-ollama-gets-defaults"],
)
def test_a_model_variable_changes_only_what_it_names(monkeypatch, in_environment, variables, expected):
    e2e = Environment(prompt_versions={"gather_facts": 1, "write_answer": 1}, models={"write_answer": in_environment})
    monkeypatch.setattr(config_module, "ENVIRONMENTS", {"e2e": e2e})
    monkeypatch.setenv("APP_ENV", "e2e")
    for name, value in variables.items():
        monkeypatch.setenv(name, value)

    assert Config().models["write_answer"] == expected


def test_the_summary_names_what_runs_without_any_server_url(monkeypatch):
    monkeypatch.setenv("MODELS_MCP_URL", "http://user:secret@models.internal/mcp")

    assert Config(environment="prod").summary() == (
        "environment prod; gather_facts v1 on ollama:qwen3.5:9b; write_answer v1 on ollama:qwen3.5:9b; "
        "servers chicago-data-mcp, models-mcp"
    )
