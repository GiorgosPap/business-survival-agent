"""The one linear graph: bind_context → gather_facts ⇄ tools → write_answer → validate → assemble.

`gather_facts`, `tools` and `write_answer` check the budgets before they work. A node that sets a
`failure` (a budget hit, a model or tool error, a failed check) sends the Run straight to END as a
couldn't-finish."""

from langchain_core.exceptions import OutputParserException
from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.runtime import Runtime
from pydantic import ValidationError

from contracts import TOOLS
from harness._internal.retries import model_error, with_model_retry
from harness.agent import nodes
from harness.agent.context import RunCtx, State
from harness.agent.explanation import Explanation

TOOL_SCHEMAS = {
    t.name: {
        "type": "function",
        "function": {"name": t.name, "description": t.description, "parameters": t.args.model_json_schema()},
    }
    for t in TOOLS.values()
}


async def gather_facts(state: State, runtime: Runtime[RunCtx]) -> State:
    if "failure" in (spent := runtime.context.budget.check()):
        return spent
    runtime.context.events.phase("planning")
    schemas = [TOOL_SCHEMAS[name] for name in runtime.context.tools]
    model = with_model_retry(runtime.context.models["gather_facts"].bind_tools(schemas))
    try:
        message = await model.ainvoke(
            state["messages"], {"run_name": "gather-facts-with-retry", "metadata": {"role": "gather_facts"}}
        )
    except Exception as e:
        return {**model_error(e), "usage": runtime.context.budget.usage()}
    return {"messages": [message], "usage": runtime.context.budget.usage()}


async def write_answer(state: State, runtime: Runtime[RunCtx]) -> State:
    if "failure" in (spent := runtime.context.budget.check()):
        return spent
    runtime.context.events.phase("writing")
    model = runtime.context.models["write_answer"].with_structured_output(Explanation, method="json_schema")
    usage = runtime.context.budget.usage
    try:
        explanation = await with_model_retry(model).ainvoke(
            [*state["messages"], HumanMessage(runtime.context.prompts.write_answer())],
            {"run_name": "write-answer-with-retry", "metadata": {"role": "write_answer"}},
        )
    except (ValidationError, OutputParserException) as e:
        return {"explanation_error": str(e), "usage": usage()}
    except Exception as e:
        return {**model_error(e), "usage": usage()}
    return {"explanation": explanation.model_dump(), "usage": usage()}


def _after_gather_facts(state: State) -> str:
    if state.get("failure"):
        return END
    return "tools" if state["messages"][-1].tool_calls else "write_answer"


def _unless_failed(next_node: str):
    def route(state: State) -> str:
        return END if state.get("failure") else next_node

    return route


def build_graph() -> CompiledStateGraph:
    g = StateGraph(State, context_schema=RunCtx)
    g.add_node("bind_context", nodes.bind_context)
    g.add_node("gather_facts", gather_facts)
    g.add_node("tools", nodes.tools)
    g.add_node("write_answer", write_answer)
    g.add_node("validate", nodes.validate)
    g.add_node("assemble", nodes.assemble)
    g.add_edge(START, "bind_context")
    g.add_edge("bind_context", "gather_facts")
    g.add_conditional_edges("gather_facts", _after_gather_facts, ["tools", "write_answer", END])
    g.add_conditional_edges("tools", _unless_failed("gather_facts"), ["gather_facts", END])
    g.add_conditional_edges("write_answer", _unless_failed("validate"), ["validate", END])
    g.add_conditional_edges("validate", _unless_failed("assemble"), ["assemble", END])
    g.add_edge("assemble", END)
    return g.compile(checkpointer=MemorySaver())
