"""The one linear graph: bind_context → tool_caller ⇄ tools → final_answer → validate → assemble."""

from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.runtime import Runtime
from pydantic import ValidationError

from agent import prompts
from agent.narrative import Narrative
from contracts import TOOLS
from harness import nodes
from harness.context import RunCtx, State

TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {"name": t.name, "description": t.description, "parameters": t.args.model_json_schema()},
    }
    for t in TOOLS.values()
]


async def tool_caller(state: State, runtime: Runtime[RunCtx]) -> State:
    runtime.context.events.phase("planning")
    model = runtime.context.models["tool_caller"].bind_tools(TOOL_SCHEMAS)
    return {"messages": [await model.ainvoke(state["messages"])]}


async def final_answer(state: State, runtime: Runtime[RunCtx]) -> State:
    runtime.context.events.phase("writing")
    model = runtime.context.models["final_answer"].with_structured_output(Narrative, method="json_schema")
    try:
        narrative = await model.ainvoke([*state["messages"], HumanMessage(prompts.FINAL_ANSWER)])
    except ValidationError as e:
        return {"narrative_error": str(e)}
    return {"narrative": narrative.model_dump()}


def _after_tool_caller(state: State) -> str:
    return "tools" if state["messages"][-1].tool_calls else "final_answer"


def _after_tools(state: State) -> str:
    return END if state.get("failure") else "tool_caller"


def _after_validate(state: State) -> str:
    return END if state.get("failure") else "assemble"


def build_graph() -> CompiledStateGraph:
    g = StateGraph(State, context_schema=RunCtx)
    g.add_node("bind_context", nodes.bind_context)
    g.add_node("tool_caller", tool_caller)
    g.add_node("tools", nodes.tools)
    g.add_node("final_answer", final_answer)
    g.add_node("validate", nodes.validate)
    g.add_node("assemble", nodes.assemble)
    g.add_edge(START, "bind_context")
    g.add_edge("bind_context", "tool_caller")
    g.add_conditional_edges("tool_caller", _after_tool_caller, ["tools", "final_answer"])
    g.add_conditional_edges("tools", _after_tools, ["tool_caller", END])
    g.add_edge("final_answer", "validate")
    g.add_conditional_edges("validate", _after_validate, ["assemble", END])
    g.add_edge("assemble", END)
    return g.compile(checkpointer=MemorySaver())
