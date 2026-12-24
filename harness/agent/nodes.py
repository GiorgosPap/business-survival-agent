"""The harness's graph nodes: everything around the two LLM calls."""

import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage, RemoveMessage, SystemMessage, ToolMessage
from langgraph.graph.message import REMOVE_ALL_MESSAGES
from langgraph.runtime import Runtime
from pydantic import ValidationError

from contracts import ToolCall, ToolError, ToolOk, ToolResult
from harness._internal import guards
from harness._internal.failures import failed
from harness._internal.pointers import MISSING, resolve
from harness._internal.retries import tool_glitch
from harness.agent import prompts
from harness.agent.context import RunCtx, State
from harness.agent.explanation import Explanation
from harness.agent.result import Answer, ToolCallRecord

HARNESS = "harness"
_QUERY_CONTEXT_KEYS = ("as_of", "run_id")


async def bind_context(state: State, runtime: Runtime[RunCtx]) -> State:
    """Starts a Run: the earlier answers of the Conversation stay, their raw tool results go."""
    earlier = []
    for answer in state.get("earlier_answers", []):
        shown = {k: v for k, v in answer.items() if k not in _QUERY_CONTEXT_KEYS}
        earlier += [HumanMessage(answer["question"]), AIMessage(json.dumps(shown, default=str, ensure_ascii=False))]
    return {
        "messages": [
            RemoveMessage(id=REMOVE_ALL_MESSAGES),
            SystemMessage(runtime.context.prompts.gather_facts(runtime.context.tools)),
            *earlier,
            HumanMessage(state["question"]),
        ],
        "results": {},
        "tool_call_records": [],
        "seen_h3": set(state.get("seen_h3", ())) | guards.h3_ids_in_text(state["question"]),
        "explanation": None,
        "explanation_error": None,
        "answer": None,
        "failure": None,
    }


async def tools(state: State, runtime: Runtime[RunCtx]) -> State:
    ctx = runtime.context
    results = dict(state["results"])
    tool_call_records = list(state["tool_call_records"])
    issued = state.get("results_issued", 0)
    seen = set(state.get("seen_h3", ()))
    replies = []

    def out(**extra: Any) -> State:
        return {
            "messages": replies,
            "results": results,
            "tool_call_records": tool_call_records,
            "results_issued": issued,
            "seen_h3": seen,
            "usage": ctx.budget.usage(),
            **extra,
        }

    try:
        for call in state["messages"][-1].tool_calls:
            rejected = guards.check_call(call["name"], call["args"], seen, ctx.tools)
            server = HARNESS if rejected else ctx.routing[call["name"]]
            for attempt in range(2):
                if "failure" in (spent := ctx.budget.check()):
                    return out(**spent)
                # IDs run on across the Conversation, so a ref copied from an earlier Run never resolves here.
                issued += 1
                result_id = f"tr_{issued:02d}"
                ctx.events.emit(ToolCall, id=result_id, server=server, tool=call["name"], args=call["args"])
                started = time.monotonic()
                with ctx.trace.tool(call["name"], call["args"], result_id=result_id, server=server) as span:
                    if rejected:
                        ok, payload = False, rejected.model_dump(exclude_none=True)
                    else:
                        ok, payload = await ctx.servers.call(server, call["name"], call["args"], ctx.query)
                    llm_part = {k: v for k, v in payload.items() if k != "ui"}
                    span.done(args=call["args"], ok=ok, llm_part=llm_part, ui=payload.get("ui"))
                ms = int((time.monotonic() - started) * 1000)
                glitch = not ok and tool_glitch(payload)
                if ok:
                    ctx.events.emit(ToolResult, id=result_id, ms=ms, ok=ToolOk(result=llm_part, ui=payload.get("ui")))
                else:
                    ctx.events.emit(ToolResult, id=result_id, ms=ms, error=ToolError.model_validate(payload))
                entry = ToolCallRecord(
                    id=result_id,
                    server=server,
                    tool=call["name"],
                    args=call["args"],
                    ok=ok,
                    error_code=None if ok else payload.get("code"),
                    ms=ms,
                    retried=glitch and attempt == 0,
                )
                tool_call_records.append(entry.model_dump())
                if not glitch:
                    break
            if glitch:
                return out(**failed("tool_unavailable", f"{call['name']} on {server}"))
            if ok:
                seen |= guards.h3_ids(llm_part)
                results[result_id] = {"tool": call["name"], "result": llm_part}
                content = {"tool_result": result_id, "result": llm_part}
            else:
                content = {"tool_result": result_id, "error": llm_part}
            replies.append(ToolMessage(content=json.dumps(content), tool_call_id=call["id"]))
            if not ok and payload.get("code") == "INVALID_ARGUMENT" and _invalid_count(tool_call_records, call["name"]) > 1:
                detail = [f"second INVALID_ARGUMENT for {call['name']}: {llm_part}"]
                return out(**failed("model_error", detail))
    except Exception as e:
        # A missing route or an error payload outside the contract is the harness's bug, not the server's.
        return out(**failed("harness_error", f"{type(e).__name__}: {e}"))
    return out()


def _invalid_count(tool_call_records: list[dict], tool: str) -> int:
    return sum(e["tool"] == tool and e["error_code"] == "INVALID_ARGUMENT" for e in tool_call_records)


async def validate(state: State, runtime: Runtime[RunCtx]) -> State:
    runtime.context.events.phase("checking")
    if state.get("explanation_error"):
        return _invalid([f"explanation does not parse: {state['explanation_error']}"])
    explanation = Explanation.model_validate(state["explanation"])
    problems = []
    if not explanation.headline.text.strip():
        problems.append("headline is empty")
    if len(explanation.claims) > prompts.MAX_CLAIMS:
        problems.append(f"{len(explanation.claims)} claims, at most {prompts.MAX_CLAIMS} allowed")
    if len(explanation.follow_ups) > prompts.MAX_FOLLOW_UPS:
        problems.append(f"{len(explanation.follow_ups)} follow-ups, at most {prompts.MAX_FOLLOW_UPS} allowed")
    problems += [f"claim {i} has no ref" for i, claim in enumerate(explanation.claims) if not claim.refs]
    problems += _ref_problems(explanation, state["results"])
    if explanation.kind == "refusal":
        needed = _REFUSAL_NEEDS.get(explanation.refusal_reason)
        if explanation.refusal_reason is None:
            problems.append("kind refusal needs a refusal_reason")
        elif needed and not any(e["error_code"] == needed for e in state["tool_call_records"]):
            problems.append(f"refusal_reason {explanation.refusal_reason} needs a {needed} tool error in this Run")
    elif _source(explanation.kind, state["results"]) is None:
        problems.append(f"kind {explanation.kind} does not fit: {_KINDS[explanation.kind].needs}")
    return _invalid(problems) if problems else {}


_REFUSAL_NEEDS = {"outside_chicago": "OUTSIDE_CHICAGO", "unsupported_category": "UNSUPPORTED_CATEGORY"}


def _no_caveats(source: dict[str, Any]) -> list[str]:
    return []


def _planned_opening_caveats(source: dict[str, Any]) -> list[str]:
    seen = any(o["seen_in_training"] for o in source["openings"])
    return ["that_not_why", *(["seen_in_training"] if seen else [])]


@dataclass(frozen=True)
class _Kind:
    """How one answer kind is checked against the tool results and copied onto the card.

    Caveats are codes only; the UI owns the wording (#11).
    """

    needs: str
    fits: Callable[[dict[str, Any]], bool]
    card: Callable[[dict[str, Any]], Any]
    caveats: Callable[[dict[str, Any]], list[str]] = _no_caveats
    as_of_today: bool = True


def _planned_openings(r: dict[str, Any], low: int, high: int) -> bool:
    return r["tool"] == "score_openings" and low <= len(r["result"]["openings"]) <= high


_KINDS = {
    "prediction": _Kind(
        needs="needs a successful score_openings with 1 Planned Opening",
        fits=lambda r: _planned_openings(r, 1, 1),
        card=lambda s: s["openings"][0],
        caveats=_planned_opening_caveats,
    ),
    "comparison": _Kind(
        needs="needs a successful score_openings with 2-4 Planned Openings",
        fits=lambda r: _planned_openings(r, 2, 4),
        card=lambda s: {"openings": s["openings"], "too_close_to_call": s["too_close_to_call"]},
        caveats=_planned_opening_caveats,
    ),
    "area_search": _Kind(
        needs="needs a successful scan_area",
        fits=lambda r: r["tool"] == "scan_area",
        card=lambda s: s,
    ),
    "history": _Kind(
        needs="needs a successful street_history",
        fits=lambda r: r["tool"] == "street_history",
        card=lambda s: {"by_year": s["by_year"], "active_on_as_of": s["active_on_as_of"]},
        as_of_today=False,
    ),
}


def _source(kind: str, results: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    """The LLM part of the last successful tool result that the answer kind is built from."""
    matches = [r["result"] for r in results.values() if _fits(kind, r)]
    return matches[-1] if matches else None


def _fits(kind: str, result: dict[str, Any]) -> bool:
    # A result of an unexpected shape just does not fit: the answer is invalid, the Run does not crash.
    try:
        return _KINDS[kind].fits(result)
    except (LookupError, TypeError):
        return False


def _ref_problems(explanation: Explanation, results: dict[str, dict[str, Any]]) -> list[str]:
    problems = []
    for where, claim in [("headline", explanation.headline), *((f"claim {i}", c) for i, c in enumerate(explanation.claims))]:
        for ref in claim.refs:
            if ref.tool_result not in results:
                problems.append(f"{where} cites {ref.tool_result}, not a tool result of this Run")
            elif resolve(results[ref.tool_result]["result"], ref.path) is MISSING:
                problems.append(f"{where} cites {ref.tool_result} at {ref.path!r}, which does not resolve")
    return problems


def _invalid(problems: list[str]) -> State:
    return failed("invalid_answer", problems)


async def assemble(state: State, runtime: Runtime[RunCtx]) -> State:
    ctx = runtime.context
    explanation = Explanation.model_validate(state["explanation"])
    answer = {
        "kind": explanation.kind,
        "run_id": ctx.query.run_id,
        "question": state["question"],
        "as_of": ctx.query.as_of,
        "explanation": explanation.model_dump(),
    }
    try:
        if explanation.kind == "refusal":
            answer["refusal"] = {"reason": explanation.refusal_reason}
        else:
            kind = _KINDS[explanation.kind]
            source = _source(explanation.kind, state["results"])
            answer[explanation.kind] = kind.card(source)
            live = ["as_of_today"] if kind.as_of_today and ctx.as_of_defaulted else []
            answer["caveats"] = [*live, *kind.caveats(source)]
        Answer.model_validate(answer)
    except (LookupError, TypeError, ValidationError) as e:
        return _invalid([f"card does not build from the tool results: {type(e).__name__}: {e}"])
    return {"answer": answer, "earlier_answers": [answer]}
