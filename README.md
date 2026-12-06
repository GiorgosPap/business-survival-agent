# Business Survival Agent

This project tells you if a walk-in business that opens in Chicago will survive its first licence term.
A LightGBM model calculates the **Survival Probability**.
An LLM explains the result with evidence from the tools.

- The plan is in [PLAN.md](PLAN.md).
- The decisions are in [docs/adr/](docs/adr/).
- The terms in **bold** are in [GLOSSARY.md](GLOSSARY.md).

## Architecture

The project has three parts. Each part has one job.

| Part | Job | Code |
|---|---|---|
| **Agent** | Decides. It selects the next tool and writes the words of the answer. | `agent/` |
| **Harness** | Controls. It checks each step, sets the limits and makes the card. | `harness/`, `contracts/` |
| **MCP servers** | Calculate. They read the data and run the model. | planned (`mcp/`) |

The name *Business Survival Agent* means all three parts together.
In this section, *agent* means only the LLM and its prompts.

### The graph

The harness is one linear LangGraph graph.
The graph has no classifier, no planner and no other agents.

```
caller (API or eval script)
   │ run(question, as_of, exclude_business_ids, thread_id)
   ▼
bind_context ─► tool_caller ⇄ tools ─► final_answer ─► validate ─► assemble ─► END
                (agent)        │        (agent)            │
                               │                           └─ invalid ─► couldn't-finish
                               │
                               │  QueryContext in MCP _meta
                               ▼
              ┌────────────────┼────────────────┐
              ▼                ▼                ▼
      chicago-data-mcp     places-mcp       models-mcp
      licences,            Busyness         Survival Probability,
      Neighbours,                           Lookalikes
      address lookup
```

1. `bind_context` starts the Run. It sets the As-of Date and the run ID.
2. `tool_caller` is the agent. It selects a tool or stops.
3. `tools` is the harness. It sends each call to the correct server. It gives the result back to the agent.
4. `tool_caller` and `tools` loop until the agent stops.
5. `final_answer` is the agent. It writes the narrative: one headline, claims and follow-ups.
6. `validate` checks the narrative. If the check fails, the Run stops with `invalid_answer`.
7. `assemble` makes the card from the narrative and the tool results.

### Where the As-of Date is bound

The harness binds the As-of Date one time, in `bind_context`.
The As-of Date, the excluded business IDs and the run ID make the **QueryContext**.

- The harness keeps the QueryContext in the LangGraph runtime context. It is not in the graph state.
- The LLM does not see the QueryContext. It cannot change it.
- The harness sends the QueryContext in the `_meta` field of each MCP request.
- The QueryContext is never a tool argument.

Because of this, a prompt or a prompt injection cannot move the date into the future.
For the reasons, see [ADR 0001](docs/adr/0001-as-of-date-by-recording-date.md) and [ADR 0003](docs/adr/0003-tool-contracts-h3-ids-and-query-context.md).

### Why the LLM never writes card numbers

A small local model can copy a number incorrectly.
For this reason, the LLM writes only words.

- The agent writes the narrative. Each claim refers to a tool-result ID (`tr_NN`) and a JSON pointer.
- `assemble` copies each number from the tool results into the card. Examples: the Survival Probability, its interval, the drivers and the Lookalikes.
- `models-mcp` is the only part that calculates the Survival Probability.
- The harness removes the `ui` part of each tool result before the LLM sees it.

A prompt such as "say 99%" cannot change the number on the card.
After the Run, Evidentrace checks each figure in a claim against its cited result ([ADR 0004](docs/adr/0004-number-checks-run-in-evidentrace.md)).
This check does not change the answer.

### What budgets do

Budgets stop a Run that goes on too long.
Each Run has its own budgets. A Conversation does not share them.

| Limit | Default |
|---|---|
| Tool calls | 12 |
| Time | 5 min |
| Tokens | 100K |
| Cost (hosted models only) | $0.50 |

If a Run hits a limit, the harness stops it.
The result is a couldn't-finish with the name of the limit.
The user never gets a half-made probability.

### What is built and what is planned

The tracer bullet ([#35](https://github.com/GiorgosPap/business-survival-agent/issues/35)) is built.
It runs one prediction Run with a fake chat model and a stub MCP server.

| Built | Planned ([Spec: Harness #34](https://github.com/GiorgosPap/business-survival-agent/issues/34)) |
|---|---|
| The graph and the entry point `Harness.run(...)` | Budgets and the counting callback |
| QueryContext in `_meta` on each call | Default As-of Date: the latest loaded data date |
| `ui` removal and the `tr_NN` ledger | The H3 ID check (the seen set) and the contract check before a call |
| Schema checks in `validate` | Ref and kind checks in `validate` |
| Card numbers for a prediction in `assemble` | Card numbers for the other answer kinds |
| Models per role in config | Retries, events (`on_event`), Langfuse and Evidentrace traces, the `contract_version` check at start-up |

The three real MCP servers are planned in [Spec: MCP servers & tool contracts](https://github.com/GiorgosPap/business-survival-agent/issues/28).

### Run the tests

The tests use a fake chat model and stub MCP servers.
You do not need Ollama or a database.

```
uv run pytest
```
