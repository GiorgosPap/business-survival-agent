"""The harness's graph nodes: everything around the two LLM calls."""

import json
import time
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage, RemoveMessage, SystemMessage, ToolMessage
from langgraph.graph.message import REMOVE_ALL_MESSAGES
from langgraph.runtime import Runtime

from agent import prompts
from agent.narrative import Narrative
from contracts import ToolCall, ToolError, ToolOk, ToolResult
from harness import guards
from harness.context import RunCtx, State
from harness.retries import tool_glitch

HARNESS = "harness"


async def bind_context(state: State, runtime: Runtime[RunCtx]) -> State:
    """Starts a Run: the earlier answers of the Conversation stay, their raw tool results go."""
    earlier = []
    for answer in state.get("earlier_answers", []):
        earlier += [HumanMessage(answer["question"]), AIMessage(json.dumps(answer, default=str, ensure_ascii=False))]
    return {
        "messages": [
            RemoveMessage(id=REMOVE_ALL_MESSAGES),
            SystemMessage(prompts.tool_caller()),
            *earlier,
            HumanMessage(state["question"]),
        ],
        "results": {},
        "ledger": [],
        "narrative": None,
        "narrative_error": None,
        "answer": None,
        "failure": None,
    }


async def tools(state: State, runtime: Runtime[RunCtx]) -> State:
    ctx = runtime.context
    results = dict(state["results"])
    ledger = list(state["ledger"])
    seen = set(state.get("seen_h3", ()))
    replies = []
    for call in state["messages"][-1].tool_calls:
        rejected = guards.check_call(call["name"], call["args"], seen)
        server = HARNESS if rejected else ctx.routing[call["name"]]
        for attempt in range(2):
            if "failure" in (spent := ctx.budget.check()):
                return {"results": results, "ledger": ledger, "seen_h3": seen, **spent}
            result_id = f"tr_{len(ledger) + 1:02d}"
            ctx.events.emit(ToolCall, id=result_id, server=server, tool=call["name"], args=call["args"])
            started = time.monotonic()
            with ctx.trace.tool(call["name"], call["args"]) as span:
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
            ledger.append(
                {
                    "id": result_id,
                    "server": server,
                    "tool": call["name"],
                    "args": call["args"],
                    "ok": ok,
                    "error_code": None if ok else payload.get("code"),
                    "ms": ms,
                    "retried": glitch and attempt == 0,
                }
            )
            if not glitch:
                break
        if glitch:
            failure = {"reason": "tool_unavailable", "detail": f"{call['name']} on {server}"}
            return {"results": results, "ledger": ledger, "seen_h3": seen, "failure": failure}
        if ok:
            seen |= guards.h3_ids(llm_part)
            results[result_id] = {"tool": call["name"], "result": llm_part}
            content = {"tool_result": result_id, "result": llm_part}
        else:
            content = {"tool_result": result_id, "error": payload}
        replies.append(ToolMessage(content=json.dumps(content), tool_call_id=call["id"]))
        if not ok and payload.get("code") == "INVALID_ARGUMENT" and _invalid_count(ledger, call["name"]) > 1:
            failure = {"reason": "model_error", "detail": [f"second INVALID_ARGUMENT for {call['name']}: {payload}"]}
            return {"messages": replies, "results": results, "ledger": ledger, "seen_h3": seen, "failure": failure, "usage": ctx.budget.usage()}
    return {"messages": replies, "results": results, "ledger": ledger, "seen_h3": seen, "usage": ctx.budget.usage()}


def _invalid_count(ledger: list[dict], tool: str) -> int:
    return sum(e["tool"] == tool and e["error_code"] == "INVALID_ARGUMENT" for e in ledger)


async def validate(state: State, runtime: Runtime[RunCtx]) -> State:
    runtime.context.events.phase("checking")
    if state.get("narrative_error"):
        return _invalid([f"narrative does not parse: {state['narrative_error']}"])
    narrative = Narrative.model_validate(state["narrative"])
    problems = []
    if not narrative.headline.text.strip():
        problems.append("headline is empty")
    if len(narrative.claims) > prompts.MAX_CLAIMS:
        problems.append(f"{len(narrative.claims)} claims, at most {prompts.MAX_CLAIMS} allowed")
    if len(narrative.follow_ups) > prompts.MAX_FOLLOW_UPS:
        problems.append(f"{len(narrative.follow_ups)} follow-ups, at most {prompts.MAX_FOLLOW_UPS} allowed")
    problems += [f"claim {i} has no ref" for i, claim in enumerate(narrative.claims) if not claim.refs]
    problems += _ref_problems(narrative, state["results"])
    if narrative.kind == "refusal":
        if narrative.refusal_reason is None:
            problems.append("kind refusal needs a refusal_reason")
    elif _source(narrative.kind, state["results"]) is None:
        problems.append(f"kind {narrative.kind} does not fit: {_NEEDS[narrative.kind]}")
    return _invalid(problems) if problems else {}


_NEEDS = {
    "prediction": "needs a successful score_openings with 1 opening",
    "comparison": "needs a successful score_openings with 2-4 openings",
    "area_search": "needs a successful scan_area",
    "history": "needs a successful street_history",
}


def _source(kind: str, results: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    """The LLM part of the last successful tool result that the answer kind is built from."""
    fits = {
        "prediction": lambda r: r["tool"] == "score_openings" and len(r["result"]["openings"]) == 1,
        "comparison": lambda r: r["tool"] == "score_openings" and 2 <= len(r["result"]["openings"]) <= 4,
        "area_search": lambda r: r["tool"] == "scan_area",
        "history": lambda r: r["tool"] == "street_history",
    }[kind]
    matches = [r["result"] for r in results.values() if fits(r)]
    return matches[-1] if matches else None


_MISSING = object()


def _resolve(doc: Any, pointer: str) -> Any:
    """RFC 6901 JSON pointer lookup; `_MISSING` when it does not resolve."""
    if pointer == "":
        return doc
    if not pointer.startswith("/"):
        return _MISSING
    for token in pointer[1:].split("/"):
        token = token.replace("~1", "/").replace("~0", "~")
        if isinstance(doc, dict) and token in doc:
            doc = doc[token]
        elif isinstance(doc, list) and token.isdigit() and int(token) < len(doc):
            doc = doc[int(token)]
        else:
            return _MISSING
    return doc


def _ref_problems(narrative: Narrative, results: dict[str, dict[str, Any]]) -> list[str]:
    problems = []
    for where, claim in [("headline", narrative.headline), *((f"claim {i}", c) for i, c in enumerate(narrative.claims))]:
        for ref in claim.refs:
            if ref.tool_result not in results:
                problems.append(f"{where} cites {ref.tool_result}, not a tool result of this Run")
            elif _resolve(results[ref.tool_result]["result"], ref.path) is _MISSING:
                problems.append(f"{where} cites {ref.tool_result} at {ref.path!r}, which does not resolve")
    return problems


def _invalid(problems: list[str]) -> State:
    return {"failure": {"reason": "invalid_answer", "detail": problems}}


async def assemble(state: State, runtime: Runtime[RunCtx]) -> State:
    ctx = runtime.context
    narrative = Narrative.model_validate(state["narrative"])
    answer = {
        "kind": narrative.kind,
        "run_id": ctx.query.run_id,
        "question": state["question"],
        "as_of": ctx.query.as_of,
        "narrative": narrative.model_dump(),
    }
    source = _source(narrative.kind, state["results"]) if narrative.kind != "refusal" else None
    if narrative.kind == "prediction":
        answer["prediction"] = source["openings"][0]
    elif narrative.kind == "comparison":
        openings = source["openings"]
        answer["comparison"] = {
            "openings": openings,
            "ranking": sorted(range(len(openings)), key=lambda i: -openings[i]["p"]),
            "too_close_to_call": source["too_close_to_call"],
        }
    elif narrative.kind == "area_search":
        answer["area_search"] = source
    elif narrative.kind == "history":
        answer["history"] = {"by_year": source["by_year"], "active_on_as_of": source["active_on_as_of"]}
    else:
        answer["refusal"] = {"reason": narrative.refusal_reason}
    answer["caveats"] = _caveats(narrative.kind, source)
    return {"answer": answer, "earlier_answers": [answer]}


def _caveats(kind: str, source: dict[str, Any] | None) -> list[str]:
    """Caveat codes only; the UI owns the wording (#11)."""
    if kind == "area_search":
        return ["as_of_today", "interval_is_calibration"]
    if kind not in ("prediction", "comparison"):
        return []
    openings = source["openings"]
    caveats = ["as_of_today", "that_not_why", "interval_is_calibration"]
    if any(o["seen_in_training"] for o in openings):
        caveats.append("seen_in_training")
    if any(_mostly_pre_2020(o["lookalikes"]["results"]) for o in openings):
        caveats.append("pool_mostly_pre_2020")
    return caveats


def _mostly_pre_2020(lookalikes: list[dict[str, Any]]) -> bool:
    return sum(lk["opening_month"] < "2020" for lk in lookalikes) * 2 > len(lookalikes)
