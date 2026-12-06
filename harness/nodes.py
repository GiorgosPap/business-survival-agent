"""The harness's graph nodes: everything around the two LLM calls."""

import json
import time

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
    for answer in state.get("history", []):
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
            if rejected:
                ok, payload = False, rejected.model_dump(exclude_none=True)
            else:
                ok, payload = await ctx.servers.call(server, call["name"], call["args"], ctx.query)
            ms = int((time.monotonic() - started) * 1000)
            glitch = not ok and tool_glitch(payload)
            if ok:
                llm_part = {k: v for k, v in payload.items() if k != "ui"}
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
    return _invalid(problems) if problems else {}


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
    if narrative.kind == "prediction":
        scored = [r["result"] for r in state["results"].values() if r["tool"] == "score_openings"]
        answer["prediction"] = scored[-1]["openings"][0]
    return {"answer": answer, "history": [answer]}
