"""Evidentrace export: one trace per Run, so the figure checks can run after it.

Placeholder until the Evidentrace SDK is public: the harness builds the trace and hands it to a
`TraceShipper`, and no shipper is wired by default. Export is off when `EVIDENTRACE_ENABLED` is false.
"""

import logging
import os
from collections.abc import Callable
from typing import Any, Protocol

from harness._internal.pointers import resolve
from harness.agent.explanation import Explanation

log = logging.getLogger(__name__)


class TraceShipper(Protocol):
    def ship(self, trace: dict[str, Any]) -> None: ...


class NullShipper:
    def ship(self, trace: dict[str, Any]) -> None:
        pass


def enabled() -> bool:
    return os.environ.get("EVIDENTRACE_ENABLED", "true").strip().lower() not in {"false", "0", "no", "off"}


def default_shipper(make: Callable[[], TraceShipper] | None = None) -> TraceShipper:
    if make is None or not enabled():
        return NullShipper()
    try:
        return make()
    except Exception as e:
        log.warning("Evidentrace export is off: %s", e)
        return NullShipper()


def checked_claims(explanation: dict[str, Any], results: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """The headline and each claim, with the values its refs cite, for `claim_figures.match`.

    Only for an answer: `validate` has already proved that every ref resolves.
    """
    e = Explanation.model_validate(explanation)
    return [
        {"text": c.text, "facts": [resolve(results[r.tool_result]["result"], r.path) for r in c.refs]}
        for c in [e.headline, *e.claims]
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
    results = state.get("results") or {}
    answered = state.get("answer") is not None
    return {
        "run_id": run_id,
        "thread_id": thread_id,
        "question": question,
        "outcome": outcome,
        "tool_calls": [
            {**record, "result": results.get(record["id"], {}).get("result")}
            for record in state.get("tool_call_records") or []
        ],
        "claims": checked_claims(state["explanation"], results) if answered else [],
        "final_output": final_output,
        "metadata": metadata,
    }


def ship(shipper: TraceShipper, trace: dict[str, Any]) -> None:
    """A failed export is logged and never changes or fails the Run."""
    try:
        shipper.ship(trace)
    except Exception:
        log.exception("Evidentrace export failed for Run %s", trace["run_id"])
