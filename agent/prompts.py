"""Placeholder prompts; the content comes from Spec: Agent & lookalikes (#30)."""

TOOL_CALLER = (
    "You answer questions about whether a walk-in business opening in Chicago would survive "
    "its first licence term. Call the tools to get the facts. Stop calling tools when you have enough."
)

FINAL_ANSWER = (
    "Write the answer narrative as JSON. Every claim cites at least one tool result ID (tr_NN) "
    "and a JSON pointer into that result."
)
