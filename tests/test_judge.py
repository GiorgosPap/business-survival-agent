import json

import pytest

from fakes import ScriptedChatModel, reply
from harness import UnknownPromptVersion
from judge import JudgeConfig, JudgedAnswer, judge_answer

SCORES = {"openings": [{"p": 0.41, "interval": [0.35, 0.47]}]}
ANSWER = JudgedAnswer(
    question="Will a café at 8f2664c1a4d1a1a opening 2023-04 survive?",
    explanation={
        "kind": "prediction",
        "headline": {"text": "Likely to survive.", "refs": [{"tool_result": "tr_01", "path": "/openings/0/p"}]},
        "claims": [{"text": "The model gives 41%.", "refs": [{"tool_result": "tr_01", "path": "/openings/0/p"}]}],
    },
    results={"tr_01": {"tool": "score_openings", "result": SCORES}},
)
JUDGE = JudgeConfig(prompt_version=1)
VERDICTS = {
    "grounded": {"verdict": "pass", "reason": "41% is the cited value."},
    "consistent": {"verdict": "fail", "reason": "41% is not likely."},
}


async def test_one_call_gives_both_verdicts_with_their_reasons():
    model = ScriptedChatModel.of(reply(json.dumps(VERDICTS)))

    judgement = await judge_answer(model, JUDGE, ANSWER)

    assert (judgement.grounded.verdict, judgement.consistent.verdict) == ("pass", "fail")
    assert judgement.consistent.reason == "41% is not likely."
    assert len(model.calls) == 1


async def test_the_judge_sees_the_question_the_explanation_and_the_tool_results():
    model = ScriptedChatModel.of(reply(json.dumps(VERDICTS)))

    await judge_answer(model, JUDGE, ANSWER)

    [message] = model.calls[0]["messages"]
    for part in (ANSWER.question, "Likely to survive.", "The model gives 41%.", "tr_01", "0.41", "0.35"):
        assert part in message["content"]


@pytest.mark.parametrize(
    "text",
    [
        "The answer looks fine to me.",
        '{"grounded": {"verdict": "pass"',
        json.dumps({"grounded": VERDICTS["grounded"]}),
        json.dumps({**VERDICTS, "grounded": {"verdict": "maybe", "reason": "?"}}),
    ],
    ids=["prose", "cut off", "one question missing", "unknown verdict"],
)
async def test_a_reply_that_does_not_parse_is_a_failure_not_a_crash(text):
    assert await judge_answer(ScriptedChatModel.of(reply(text)), JUDGE, ANSWER) is None


async def test_a_judge_that_cannot_be_reached_is_not_counted_as_a_bad_reply():
    with pytest.raises(ConnectionError):
        await judge_answer(ScriptedChatModel.of(ConnectionError("Ollama is down")), JUDGE, ANSWER)


@pytest.fixture
def no_judge_variables(monkeypatch):
    monkeypatch.delenv("JUDGE_MODEL", raising=False)
    monkeypatch.delenv("JUDGE_PROMPT_VERSION", raising=False)


def test_the_default_judge(no_judge_variables):
    judge = JudgeConfig()

    assert (judge.model.model, judge.prompt_version) == ("ollama:gemma4:12b", 1)
    assert (judge.model.kwargs["num_ctx"], judge.model.kwargs["temperature"]) == (16384, 0)


def test_an_environment_variable_changes_the_judge_model(no_judge_variables, monkeypatch):
    monkeypatch.setenv("JUDGE_MODEL", "anthropic:claude-haiku-5-5")

    model = JudgeConfig().model

    assert (model.model, dict(model.kwargs)) == ("anthropic:claude-haiku-5-5", {})


def test_a_prompt_version_with_no_file_stops_the_eval_at_start_up(no_judge_variables, monkeypatch):
    monkeypatch.setenv("JUDGE_PROMPT_VERSION", "99")

    with pytest.raises(UnknownPromptVersion, match="judge has no version 99"):
        JudgeConfig()


@pytest.mark.parametrize(("version", "sha8"), [(1, "b4351919")])
def test_the_text_of_a_judge_prompt_version_never_changes(version, sha8):
    assert JudgeConfig(prompt_version=version).prompt_hashes == {"judge": sha8}, "add a new version instead"
