# What is built and what is planned

The harness ([Spec: Harness #34](https://github.com/GiorgosPap/business-survival-agent/issues/34)) is built.
The tests run it with a fake chat model and stub MCP servers.

| Built (harness) | Planned |
|---|---|
| The graph and the entry point `Harness.run(...)`. Each Run gives one `answer` or one `run_failed`. | `get_neighbourhood`, `get_busyness` and `street_history` — they wait on the Data & labels and Features & baselines pipelines |
| QueryContext in `_meta` on each call. Default As-of Date: the latest loaded data date. | `score_openings` and `scan_area` — they wait on a trained model |
| `ui` removal. `tr_NN` IDs that are unique in a Conversation. | `places-mcp` (the Busyness server) |
| The H3 ID check (the seen set) and the contract check before a call | |
| Schema, ref and kind checks in `validate` | |
| Cards for the five answer kinds in `assemble`, with caveat codes | |
| Budgets, retries, events (`on_event`) and Conversations (`thread_id`) | |
| Langfuse and Evidentrace traces. The `contract_version` check at start-up. | |
| Models per role in config | |
| The Runs API (`api/`): `POST /runs`, the SSE event stream, and the events of each Run in memory | |
| The Ask page in `ui/`: the question box, the step list and the prediction verdict ([#69](https://github.com/GiorgosPap/business-survival-agent/issues/69)) | The other parts of the UI ([#29](https://github.com/GiorgosPap/business-survival-agent/issues/29)) |

| Built (chicago-data-mcp, [#28](https://github.com/GiorgosPap/business-survival-agent/issues/28)) | Planned |
|---|---|
| `resolve_location`, `resolve_area`, `find_business`, `street_history` | `get_neighbourhood` ([#59](https://github.com/GiorgosPap/business-survival-agent/issues/59)) |
| The `*_as_of` SQL functions: each read of the data goes through them | `models-mcp`: `score_openings`, `scan_area` ([#60](https://github.com/GiorgosPap/business-survival-agent/issues/60)) |
| The Census Geocoder client | `places-mcp`: `get_busyness` ([#61](https://github.com/GiorgosPap/business-survival-agent/issues/61)) |
| Real business licences and Walk-in Categories: `data.ingest`, `data.build` | The other sources and the labels of the Data & labels spec ([#32](https://github.com/GiorgosPap/business-survival-agent/issues/32)) |
