"""Evidentrace export: each Run's trace, with the contract and rules that check its figures (ADR 0004).

The harness only ships the trace and never reads the verdict. Export is off when `EVIDENTRACE_ENABLED`
is false, or the optional `evidentrace_sdk` is not installed or not configured. The SDK is private, so it
is not in the lock file; install it into the venv with `uv pip install <path to the sdk>`. It reads its
settings from the environment (`EVIDENTRACE_DEV_ENGINE_URL`, or `EVIDENTRACE_API_URL` + `_API_TOKEN` +
`_ACCOUNT_ID`) and sends in the background.
"""

import json
import logging
import os
from collections.abc import Callable
from typing import Any, Protocol

from agent.narrative import Narrative
from harness.comparators import claim_figures
from harness.pointers import resolve
from harness.result import Answer

log = logging.getLogger(__name__)

COMPARATORS = {"claim_figures": claim_figures.match}

OUTPUT_CONTRACT = {
    "version": 1,
    "agent_id": "business-survival-agent",
    "sources": {"checked_answer": {"from": "llm_json", "node": "last_substantive"}},
    "collections": {
        "claims": {"source": "checked_answer", "path": "claims[*]", "discover": {"enabled": False}},
    },
    "fields": {},
    # The engine resolves only sources, collections and fields; it keeps this for readers of the trace.
    "answer_schema": Answer.model_json_schema(mode="serialization"),
}

# The engine skips a rule whose intent is empty, so the question stands in as the intent.
VERIFICATION_RULES = [
    {
        "id": "every_figure_matches_its_refs",
        "type": "claim_figures",
        "intent": {"from": "user_input"},
        "facts": {"from": "contract_collection", "collection": "claims"},
    }
]


class TraceShipper(Protocol):
    def ship(self, trace: dict[str, Any]) -> None: ...


class NullShipper:
    def ship(self, trace: dict[str, Any]) -> None:
        pass


class EvidentraceShipper:
    """Ships through the Evidentrace SDK; custom comparators reach only a local or self-hosted engine."""

    def __init__(self) -> None:
        import evidentrace_sdk

        self._sdk = evidentrace_sdk
        evidentrace_sdk.init()
        for name, match in COMPARATORS.items():
            evidentrace_sdk.register_comparator(name, match)

    def ship(self, trace: dict[str, Any]) -> None:
        self._sdk.log_trace(trace)


def enabled() -> bool:
    return os.environ.get("EVIDENTRACE_ENABLED", "true").strip().lower() not in {"false", "0", "no", "off"}


def default_shipper(make: Callable[[], TraceShipper] = EvidentraceShipper) -> TraceShipper:
    if not enabled():
        return NullShipper()
    try:
        return make()
    except (ImportError, ValueError) as e:
        log.warning("Evidentrace export is off: %s", e)
        return NullShipper()


def checked_claims(narrative: dict[str, Any], results: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """The headline and each claim, with the values its refs cite, for the `claim_figures` comparator.

    Only for an answer: `validate` has already proved that every ref resolves.
    """
    n = Narrative.model_validate(narrative)
    return [
        {"text": c.text, "facts": [resolve(results[r.tool_result]["result"], r.path) for r in c.refs]}
        for c in [n.headline, *n.claims]
    ]


def run_trace(
    *,
    question: str,
    run_id: str,
    thread_id: str,
    state: dict[str, Any],
    outcome: str,
    final_output: Any,
    metadata: dict[str, Any],
) -> dict[str, Any]:
    """One Run in the SDK's `log_trace` shape. The last LLM step holds the claims the rules check."""
    results = state.get("results") or {}
    answered = state.get("answer") is not None
    tools = [
        {
            "kind": "tool",
            "name": e["tool"],
            "input": e["args"],
            "output": results.get(e["id"], {}).get("result"),
            "error": e["error_code"],
            "metadata": {"tool_result": e["id"], "server": e["server"], "ms": e["ms"]},
        }
        for e in state.get("ledger") or []
    ]
    claims = checked_claims(state["narrative"], results) if answered else []
    checked = {"kind": "llm", "name": "final_answer", "output": {"content": json.dumps({"claims": claims})}}
    return {
        "trace_id": run_id,
        "user_input": question,
        "session_id": thread_id,
        "steps": [*tools, checked],
        "final_output": json.dumps(final_output, default=str),
        "status": "completed" if answered else "error",
        "metadata": {
            **metadata,
            "outcome": outcome,
            "output_contract": OUTPUT_CONTRACT,
            "verification_rules": VERIFICATION_RULES,
        },
    }


def ship(shipper: TraceShipper, trace: dict[str, Any]) -> None:
    """A failed export is logged and never changes or fails the Run."""
    try:
        shipper.ship(trace)
    except Exception:
        log.exception("Evidentrace export failed for Run %s", trace["trace_id"])
