import json
import subprocess
import sys

import pytest
from pydantic import ValidationError

from scripts import run_agent
from scripts.run_agent import ANSWERS, Plan, Queue, Review, diff_lines, prompt, review_payload

PLAN = {"issues": [{"number": 12, "comment": "Confirmed.", "tag": "easy-call"}]}


@pytest.fixture
def fake_claude(tmp_path, monkeypatch):
    """Puts a `claude` on PATH that saves its input and arguments, and answers with the given events."""

    def install(*events: dict, exit_code: int = 0):
        lines = "\n".join(json.dumps(event) for event in events)
        script = tmp_path / "claude"
        script.write_text(
            f"#!{sys.executable}\n"
            "import json, pathlib, sys\n"
            f"pathlib.Path({str(tmp_path / 'call.json')!r}).write_text(json.dumps([sys.argv[1:], sys.stdin.read()]))\n"
            f"print({lines!r})\n"
            f"sys.exit({exit_code})\n"
        )
        script.chmod(0o755)
        monkeypatch.setenv("PATH", str(tmp_path), prepend=":")
        return lambda: json.loads((tmp_path / "call.json").read_text())

    return install


def finished(**fields) -> dict:
    return {"type": "result", "is_error": False, "result": "Done."} | fields


def test_the_agent_gets_its_prompt_and_schema_and_its_answer_comes_back(fake_claude, capsys):
    said = {"type": "assistant", "message": {"content": [{"type": "text", "text": "Reading #12"}]}}
    call = fake_claude(said, finished(structured_output=PLAN))

    assert run_agent.run("explore") == Plan.model_validate(PLAN)
    arguments, given = call()
    assert given == prompt("explore")
    assert json.loads(arguments[arguments.index("--json-schema") + 1]) == Plan.model_json_schema()
    assert "Reading #12" in capsys.readouterr().out


def test_the_log_shows_each_command_who_ran_it_and_the_cost(fake_claude, capsys):
    def used(tool_input: dict, parent: str | None = None) -> dict:
        block = {"type": "tool_use", "name": "Bash", "input": tool_input}
        return {"type": "assistant", "parent_tool_use_id": parent, "message": {"content": [block]}}

    fake_claude(
        used({"command": "npm test\necho done"}),
        used({"command": "git diff", "description": "Show the diff"}, parent="toolu_1"),
        finished(num_turns=12, duration_ms=90_000, total_cost_usd=1.5),
    )
    run_agent.run("implement")
    assert capsys.readouterr().out.splitlines() == [
        "> Bash npm test",
        "    > Bash Show the diff",
        "= 12 turns, 1.5 min, $1.50",
    ]


def test_an_agent_with_no_answer_type_returns_nothing(fake_claude):
    call = fake_claude(finished())
    assert run_agent.run("implement") is None
    assert "--json-schema" not in call()[0]


@pytest.mark.parametrize(
    ("events", "exit_code"),
    [([finished(is_error=True, result="Usage limit reached")], 0), ([finished()], 1), ([{"type": "system"}], 0)],
    ids=["error result", "exit code", "no result"],
)
def test_a_failed_agent_stops_the_step(fake_claude, events, exit_code):
    fake_claude(*events, exit_code=exit_code)
    with pytest.raises(SystemExit, match="The implement agent failed"):
        run_agent.run("implement")


def test_a_missing_answer_stops_the_step(fake_claude):
    fake_claude(finished())
    with pytest.raises(SystemExit, match="returned no answer"):
        run_agent.run("explore")


def test_a_tag_that_the_workflow_does_not_know_is_refused():
    with pytest.raises(ValidationError, match="tag"):
        Plan.model_validate({"issues": [PLAN["issues"][0] | {"tag": "probably-easy"}]})


def queue(*tickets: tuple[int, list[int]]) -> dict:
    return {
        "tickets": [
            {"position": position, "title": "T", "body": "B", "shape": "ui-only", "depends_on": depends_on}
            for position, depends_on in tickets
        ]
    }


def test_a_queue_can_depend_on_earlier_tickets():
    assert len(Queue.model_validate(queue((1, []), (2, [1]), (3, [1, 2]))).tickets) == 3


@pytest.mark.parametrize(
    ("tickets", "problem"),
    [
        ([(1, []), (1, [])], "positions must be 1 to 2"),
        ([(1, []), (3, [])], "positions must be 1 to 2"),
        ([(1, [1])], "Ticket 1 depends on"),
        ([(1, [2]), (2, [])], "Ticket 1 depends on"),
        ([(1, []), (2, [1, 9])], "Ticket 2 depends on"),
    ],
    ids=["repeat", "gap", "itself", "later ticket", "no such ticket"],
)
def test_a_queue_that_can_never_finish_is_refused(tickets, problem):
    with pytest.raises(ValidationError, match=problem):
        Queue.model_validate(queue(*tickets))


def test_the_review_prompt_gets_its_values_from_the_environment(monkeypatch):
    for name, value in {
        "PR_NUMBER": "101",
        "BASE_REF": "main",
        "BRANCH": "feedback-modal",
        "HEAD_SHA": "abc1234",
    }.items():
        monkeypatch.setenv(name, value)
    text = prompt("review")
    assert "pull request #101" in text
    assert "`origin/main`" in text
    assert "--since abc1234" in text
    assert "{{" not in text


@pytest.mark.parametrize("name", sorted(ANSWERS.keys() - {"review"}))
def test_every_other_prompt_needs_no_values(name):
    assert "{{" not in prompt(name)


@pytest.fixture
def diff(tmp_path) -> str:
    """A real diff: line 10 of a.py changed, new.py added, gone.py deleted."""

    def git(*args: str) -> str:
        identity = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
        return subprocess.run(
            ["git", *identity, *args], cwd=tmp_path, check=True, capture_output=True, text=True
        ).stdout

    git("init", "-q")
    source = [f"line {n}\n" for n in range(1, 21)]
    (tmp_path / "a.py").write_text("".join(source))
    (tmp_path / "gone.py").write_text("x\n")
    git("add", ".")
    git("commit", "-qm", "base")
    source[9] = "++ b/not-a-header\n"
    (tmp_path / "a.py").write_text("".join(source))
    (tmp_path / "new.py").write_text("one\ntwo\n")
    (tmp_path / "gone.py").unlink()
    git("add", ".")
    return git("diff", "--cached")


def test_only_the_new_side_of_each_hunk_takes_comments(diff):
    assert diff_lines(diff) == {"a.py": set(range(7, 14)), "new.py": {1, 2}}


def test_a_finding_outside_the_diff_goes_in_the_body(diff):
    inside = {"path": "a.py", "line": 10, "body": "Wrong word."}
    outside = [{"path": "a.py", "line": 20, "body": "Too far."}, {"path": "b.py", "line": 1, "body": "No such file."}]
    payload = review_payload(Review.model_validate({"comments": [inside, *outside]}), diff, "abc")

    assert payload["comments"] == [inside | {"side": "RIGHT"}]
    assert (payload["commit_id"], payload["event"]) == ("abc", "COMMENT")
    assert "`a.py:20`** (not in the diff): Too far." in payload["body"]
    assert "`b.py:1`** (not in the diff): No such file." in payload["body"]
    assert "Wrong word." not in payload["body"]


def test_a_review_with_no_finding_has_an_empty_body(diff):
    payload = review_payload(Review(comments=[]), diff, "abc")
    assert (payload["body"], payload["comments"]) == ("", [])
