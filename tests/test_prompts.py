import pytest

from fakes import ScriptedChatModel, explanation, reply
from harness import Config, Prompts, UnknownPromptVersion
from harness.config import ENVIRONMENTS

V1 = {"gather_facts": 1, "write_answer": 1}


@pytest.mark.parametrize(
    ("prompt", "version", "sha8"),
    [
        ("gather_facts", 1, "3cdd478b"),
        ("gather_facts", 2, "e9e3b729"),
        ("write_answer", 1, "7b3649da"),
    ],
)
def test_the_text_of_a_prompt_version_never_changes(prompt, version, sha8):
    assert Prompts({**V1, prompt: version}).hashes[prompt] == sha8, f"add a new version of {prompt} instead"


@pytest.mark.parametrize("environment", ENVIRONMENTS)
def test_every_environment_uses_prompt_versions_that_exist(environment):
    Prompts(Config(environment=environment).prompt_versions)


def test_app_env_picks_the_environment_and_local_is_the_default(monkeypatch):
    monkeypatch.delenv("APP_ENV", raising=False)
    assert Config().environment == "local"

    monkeypatch.setenv("APP_ENV", "prod")
    assert Config().environment == "prod"


def test_the_agent_may_score_a_cell_from_the_question_without_an_address():
    rules = Prompts({**V1, "gather_facts": 2}).gather_facts(["resolve_location", "score_openings"])

    assert "15-character cell ID" in rules


def test_an_environment_variable_overrides_the_version_of_one_prompt(monkeypatch):
    monkeypatch.setenv("GATHER_FACTS_PROMPT_VERSION", "7")

    assert Config().prompt_versions == {**V1, "gather_facts": 7}


def test_a_version_with_no_file_stops_the_harness_at_start_up(monkeypatch, make_harness):
    monkeypatch.setenv("WRITE_ANSWER_PROMPT_VERSION", "99")

    with pytest.raises(UnknownPromptVersion, match="write_answer has no version 99"):
        make_harness(ScriptedChatModel.of())


async def test_a_run_sends_the_chosen_prompts_and_names_them_in_its_result(make_harness, models_mcp):
    model = ScriptedChatModel.of(reply(), explanation(kind="refusal", refusal_reason="out_of_scope"))

    result = await make_harness(model, environment="e2e").run("What is the rent here?")

    prompts = Prompts(V1)
    gather, write = model.calls
    assert gather["messages"][0]["content"] == prompts.gather_facts(
        ["resolve_location", "score_openings", "scan_area", "get_neighbourhood", "street_history"]
    )
    assert write["messages"][-1]["content"] == prompts.write_answer()
    assert (result.app_env, result.prompt_versions) == ("e2e", V1)
