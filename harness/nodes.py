"""The harness's graph nodes: everything around the two LLM calls."""

import json
import time

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langgraph.runtime import Runtime

from agent import prompts
from agent.narrative import Narrative
from contracts import ToolCall, ToolError, ToolOk, ToolResult
from harness.context import RunCtx, State
from harness.retries import tool_glitch


async def bind_context(state: State, runtime: Runtime[RunCtx]) -> State:
    return {
        "messages": [SystemMessage(prompts.tool_caller()), HumanMessage(state["question"])],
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
    replies = []
    for call in state["messages"][-1].tool_calls:
        server = ctx.routing[call["name"]]
        for attempt in range(2):
            result_id = f"tr_{len(ledger) + 1:02d}"
            ctx.events.emit(ToolCall, id=result_id, server=server, tool=call["name"], args=call["args"])
            started = time.monotonic()
            with ctx.trace.tool(call["name"], call["args"]) as span:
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
            return {"results": results, "ledger": ledger, "failure": failure}
        if ok:
            results[result_id] = {"tool": call["name"], "result": llm_part}
            content = {"tool_result": result_id, "result": llm_part}
        else:
            content = {"tool_result": result_id, "error": payload}
        replies.append(ToolMessage(content=json.dumps(content), tool_call_id=call["id"]))
    return {"messages": replies, "results": results, "ledger": ledger}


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
    return {"answer": answer}
