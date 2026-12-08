"""Placeholder prompts; the content comes from Spec: Agent & lookalikes (#30).

Prompts are `str.format` templates. `PROMPT_HASHES` identifies the templates and the tool descriptions.
"""

import hashlib
import json

from contracts import TOOLS

MAX_CLAIMS = 8
MAX_FOLLOW_UPS = 3

TOOL_CALLER = (
    "You answer questions about whether a walk-in business opening in Chicago would survive "
    "its first licence term. Call the tools ({tool_names}) to get the facts. "
    "Stop calling tools when you have enough."
)

FINAL_ANSWER = (
    "Write the answer explanation as JSON: a headline, at most {max_claims} claims and at most "
    "{max_follow_ups} follow-ups. Every claim cites at least one tool result ID (tr_NN) "
    "and a JSON pointer into that result."
)


def tool_caller() -> str:
    return TOOL_CALLER.format(tool_names=", ".join(TOOLS))


def final_answer() -> str:
    return FINAL_ANSWER.format(max_claims=MAX_CLAIMS, max_follow_ups=MAX_FOLLOW_UPS)


def _sha8(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:8]


PROMPT_HASHES: dict[str, str] = {
    "tool_caller": _sha8(TOOL_CALLER),
    "final_answer": _sha8(FINAL_ANSWER),
    "tools": _sha8(json.dumps({name: t.description for name, t in TOOLS.items()}, sort_keys=True)),
}
