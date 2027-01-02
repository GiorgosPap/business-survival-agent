"""Runs one agent of the agent workflows: Claude Code, with a prompt from .github/agents/.

    uv run python scripts/run_agent.py explore --output plan.json

An agent with an answer type must return JSON of that type, which goes to `--output`. The workflow acts on it.
Claude runs with no permission checks, so run this only on a machine that you can throw away.
"""

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

ROOT = Path(__file__).resolve().parents[1]
PROMPTS = ROOT / ".github" / "agents"
MODEL = "claude-opus-5-6"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ExploredIssue(_Strict):
    number: int
    duplicate_of: int | None = Field(
        None, description="Only on a duplicate: the oldest issue in the batch that it duplicates. That issue survives."
    )
    comment: str = Field(min_length=1, description="The Markdown comment to post on the issue, as it is.")
    tag: Literal["easy-call", "needs-a-human"] = Field(
        description="`easy-call` starts the build immediately, with no person in between. When in doubt, `needs-a-human`. "
        "Ignored on a duplicate."
    )


class Plan(_Strict):
    issues: list[ExploredIssue] = Field(description="Every issue in the batch, exactly once.")


class Comment(_Strict):
    path: str = Field(min_length=1, description="Relative to the repository root.")
    line: int = Field(gt=0, description="A line of the file as it is now, inside a hunk of the diff against the base.")
    body: str = Field(
        min_length=1, description="The finding, in Markdown: the rule or spec line it breaks, and what to do instead."
    )


class Review(_Strict):
    comments: list[Comment] = Field(description="One entry for each finding you left unfixed. Can be empty.")


class Ticket(_Strict):
    position: int = Field(ge=1, description="Build order: 1, 2, 3 and so on, with no gap and no repeat.")
    title: str = Field(max_length=100, description="What the ticket delivers, not which layer it edits.")
    body: str = Field(
        description="Markdown, with a `## What` and a `## Done when`. The review checks the pull request against "
        "`Done when`, so a reader must be able to check it from a diff."
    )
    shape: Literal["python-module", "contract-change", "sql-change", "ui-only", "cross-cutting"] = Field(
        description="Where most of the change is. `cross-cutting` is usually a ticket to split."
    )
    depends_on: list[Annotated[int, Field(ge=1)]] = Field(
        description="Earlier positions to finish first. Empty when the ticket can be built immediately."
    )


class Queue(_Strict):
    tickets: list[Ticket] = Field(
        min_length=1, max_length=12, description="In build order. More than about 8 means the spec is really two specs."
    )

    @model_validator(mode="after")
    def every_ticket_can_be_built(self) -> Self:
        # The chain never builds a ticket with a dependency that cannot close, and reports the queue as drained.
        positions = [ticket.position for ticket in self.tickets]
        if positions != list(range(1, len(positions) + 1)):
            raise ValueError(f"The positions must be 1 to {len(positions)}, in order. They are {positions}.")
        for ticket in self.tickets:
            if any(needed >= ticket.position for needed in ticket.depends_on):
                raise ValueError(
                    f"Ticket {ticket.position} depends on {ticket.depends_on}: use earlier positions only."
                )
        return self


ANSWERS: dict[str, type[BaseModel] | None] = {
    "explore": Plan,
    "implement": None,
    "review": Review,
    "decompose": Queue,
    "build": None,
}


def prompt(name: str) -> str:
    """The prompt of an agent, with each {{NAME}} replaced by that environment variable."""
    text = (PROMPTS / f"{name}.md").read_text()
    return re.sub(r"\{\{(\w+)\}\}", lambda match: os.environ[match[1]], text)


def show(event: dict) -> None:
    """Prints what the agent says, which tools it uses and what the run cost, so that the log is readable."""
    if event["type"] == "result":
        minutes, cost = event.get("duration_ms", 0) / 60_000, event.get("total_cost_usd", 0)
        print(f"= {event.get('num_turns', 0)} turns, {minutes:.1f} min, ${cost:.2f}", flush=True)
    if event["type"] != "assistant":
        return
    indent = "    " if event.get("parent_tool_use_id") else ""  # the work of a subagent
    for block in event["message"]["content"]:
        if block["type"] == "text":
            print(indent + block["text"], flush=True)
        elif block["type"] == "tool_use":
            given = block["input"]
            detail = given.get("description") or given.get("file_path") or given.get("command") or ""
            first_line = detail.strip().partition("\n")[0][:200]
            print(f"{indent}> {block['name']} {first_line}".rstrip(), flush=True)


def run(name: str) -> BaseModel | None:
    """Runs the agent to its end and returns its answer. Exits when the agent fails."""
    answer = ANSWERS[name]
    command = ["claude", "-p", "--model", MODEL, "--dangerously-skip-permissions"]
    command += ["--output-format", "stream-json", "--verbose"]
    if answer:
        command += ["--json-schema", json.dumps(answer.model_json_schema())]

    result: dict = {}
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, cwd=ROOT) as claude:
        claude.stdin.write(prompt(name))
        claude.stdin.close()
        for line in claude.stdout:
            event = json.loads(line)
            show(event)
            if event["type"] == "result":
                result = event
    if claude.returncode or not result or result.get("is_error"):
        sys.exit(f"The {name} agent failed: {result.get('result') or f'exit code {claude.returncode}'}")
    if not answer:
        return None
    if result.get("structured_output") is None:
        sys.exit(f"The {name} agent returned no answer.")
    return answer.model_validate(result["structured_output"])


def diff_lines(diff: str) -> dict[str, set[int]]:
    """The lines of each file that GitHub accepts a review comment on: the new side of every hunk."""
    files: dict[str, set[int]] = {}
    lines: set[int] | None = None
    in_header = False
    number = 0
    for line in diff.split("\n"):
        if line.startswith("diff --git "):
            in_header, lines = True, None
        elif in_header and line.startswith("+++ b/"):
            lines = files.setdefault(line.removeprefix("+++ b/").rstrip("\t"), set())
        elif hunk := re.match(r"@@ -\d+(?:,\d+)? \+(\d+)", line):
            in_header, number = False, int(hunk[1])
        elif not in_header and lines is not None and line.startswith(("+", " ")):
            lines.add(number)
            number += 1
    return files


def review_payload(review: Review, diff: str, commit: str) -> dict:
    """The review for GitHub's API. GitHub refuses all of it for one comment outside the diff, so those go in the body.

    The body is empty when the review left no finding.
    """
    allowed = diff_lines(diff)
    comments, outside = [], []
    for comment in review.comments:
        if comment.line in allowed.get(comment.path, ()):
            comments.append(comment.model_dump() | {"side": "RIGHT"})
        else:
            outside.append(f"**`{comment.path}:{comment.line}`** (not in the diff): {comment.body}")
    intro = (
        ["The findings that this review left for you. The verdict is in its own comment."] if review.comments else []
    )
    return {
        "commit_id": commit,
        "event": "COMMENT",
        "body": "\n\n".join(intro + outside),
        "comments": comments,
    }


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True, text=True).stdout


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("agent", choices=ANSWERS)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if bool(ANSWERS[args.agent]) != bool(args.output):
        parser.error("give --output for the agents that return an answer, and only for them")

    answer = run(args.agent)
    if isinstance(answer, Review):
        diff = git("-c", "core.quotePath=false", "diff", f"origin/{os.environ['BASE_REF']}...HEAD")
        payload = review_payload(answer, diff, git("rev-parse", "HEAD").strip())
    elif answer:
        payload = answer.model_dump(exclude_none=True)
    else:
        return
    args.output.write_text(json.dumps(payload))


if __name__ == "__main__":
    main()
