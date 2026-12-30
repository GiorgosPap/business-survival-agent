# Business Survival Agent

This project tells you if a walk-in business that opens in Chicago will survive its first licence term.
A LightGBM model calculates the **Survival Probability**.
An LLM explains the result with evidence from the tools.

It builds on my MSc thesis (later extended during PhD studies), which showed that a new venue's neighbours predict its footfall
([JAISE 2020](https://journals.sagepub.com/doi/full/10.3233/AIS-200561)).
This project asks the same kind of question at city scale, with a harder outcome: licence survival.

## Prototype

**[Try the prototype](https://giorgospap.github.io/business-survival-agent/prototypes/ask-page.html)**

![Ask page prototype: a question, the agent steps, the map, and the answer card](docs/prototypes/ask-page.gif)

## Architecture

The project has three parts. Each part has one job.

| Part | Job | Code |
|---|---|---|
| **Agent** | Decides. It selects the next tool and writes the words of the answer. | `harness/agent/` |
| **Harness** | Controls. It checks each step, sets the limits and makes the card. | the other files of `harness/`, and `contracts/` |
| **MCP servers** | Calculate. They read the data and run the model. | `chicago_data_mcp/` (3 of 8 tools); `places-mcp`, `models-mcp` and the other 5 tools are planned |

The name *Business Survival Agent* means all three parts together.
In this section, *agent* means only the LLM and its prompts.

### The graph

The harness is one linear LangGraph graph.
The graph has no classifier, no planner and no other agents.

```
caller (API or eval script)
   │ run(question, as_of, exclude_business_ids, thread_id)
   ▼
bind_context ─► gather_facts ⇄ tools ─► write_answer ─► validate ─► assemble ─► END
                (agent)        │        (agent)            │
                               │                           └─ invalid ─► couldn't-finish
                               │
                               │  QueryContext in MCP _meta
                               ▼
              ┌────────────────┼────────────────┐
              ▼                ▼                ▼
      chicago-data-mcp     places-mcp       models-mcp
      licences,            Busyness         Survival Probability,
      Neighbours,          (tools come      Lookalikes
      address lookup       with #28)
```

1. `bind_context` starts the Run. It sets the As-of Date and the run ID.
2. `gather_facts` is the agent. It selects a tool or stops.
3. `tools` is the harness. It sends each call to the correct server. It gives the result back to the agent.
4. `gather_facts` and `tools` loop until the agent stops.
5. `write_answer` is the agent. It writes the explanation: one headline, claims and follow-ups.
6. `validate` checks the explanation. If the check fails, the Run stops with `invalid_answer`.
7. `assemble` makes the card from the explanation and the tool results.

### Prompt versions

The agent has two prompts: `gather_facts` and `write_answer`. Each version is a file in `harness/agent/prompts/`.
`ENVIRONMENTS` in `harness/config.py` sets the versions that each environment uses.
`APP_ENV` selects the environment: `local` (the default), `e2e` or `prod`.
An environment can also set its own models and Run budgets. If it does not, it uses the defaults.
An environment variable has priority over the environment. `_Variables` in `harness/config.py` lists them all.

To change a prompt:

1. Copy the file of the last version, for example `gather_facts_v1.py` to `gather_facts_v2.py`. Change the text in the copy.
2. Add the version to `_VERSIONS` in `harness/agent/prompts/__init__.py`, and its hash to `tests/test_prompts.py`.
3. Set the version for `local` in `ENVIRONMENTS`. When the results are good, set it for `e2e` and `prod`.

Do not change the text of a version that is in use. A test fails if you do.
To try a version one time, set `GATHER_FACTS_PROMPT_VERSION` or `WRITE_ANSWER_PROMPT_VERSION`.
Each trace shows the environment, the prompt versions and the prompt hashes.
At startup, the API log shows the environment, the prompt versions and the models.
An unknown environment or version, or a variable with an incorrect value, stops the harness at startup.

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

- The agent writes the explanation. Each claim refers to a tool-result ID (`tr_NN`) and a JSON pointer.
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

### Run the API

The API starts the harness. It needs Ollama and `chicago-data-mcp` with real data.
The other two servers are not built. To use one, set `PLACES_MCP_URL` or `MODELS_MCP_URL`.
The agent gets only the tools that the connected servers offer.

```
ollama pull qwen3.5:4b
GATHER_FACTS_MODEL=ollama:qwen3.5:4b WRITE_ANSWER_MODEL=ollama:qwen3.5:4b WRITE_ANSWER_REASONING=false \
  uv run uvicorn api.main:app --factory --port 8000
```

Without the two variables, the harness uses `qwen3.5:9b`.

To send traces to Langfuse, copy `.env.example` to `.env` and write your keys in it.
Then use `uv run --env-file .env` as an alternative to `uv run`. The harness does not read `.env` itself.
`LANGFUSE_TRACING_ENVIRONMENT` keeps your local Runs apart from other traces.

| Request | Result |
|---|---|
| `POST /runs` with `{question, thread_id?}` | `{run_id}`. Each Run with no `thread_id` starts a new Conversation. If the Conversation has a Run that is not complete, the result is 409. |
| `GET /runs/{id}/events` | The events of the Run, in order, as server-sent events (SSE). The stream stops after `answer` or `run_failed`. With `Last-Event-ID`, the stream starts after that event. After the last event, the result is 204. |
| `GET /runs/{id}` | The events of the Run until now, as a JSON list |
| `POST /feedback` with `{title, description, page?}` | `{issueUrl}`: the new GitHub issue. An error gives `{error}`. |

To send feedback from the UI, set `GITHUB_REPO` and `GITHUB_TOKEN` in `.env` (see `.env.example`), and start the API with `uv run --env-file .env`.
The API has no sign-in. Thus all callers share one limit of 10 reports in 10 minutes. Do not make the API public with a token set.

The API keeps the Runs and the Conversations in memory. The API does not delete them. A restart deletes them.
To continue a Conversation, send the `thread_id` from `run_started` with the next question.
To write the JSON Schema of the events, the Answer and the tool contracts, use `uv run python -m api.schema`.

### Run the UI

The UI is a React app in `ui/`. It needs Node 22 (see `ui/.nvmrc`).
The UI sends `/api/...` requests to the API on port 8000. Set `API_URL` to use a different address. Start the API first.

```
cd ui
npm install
npm run dev
```

The map uses OpenFreeMap tiles. Set `VITE_MAP_STYLE_URL` to use a different MapLibre style.

The TS types of the events and the Answer come from `contracts/schema/`. Do not edit them.
When the schema changes, write the types again with `npm run gen:types`.
A test fails when the types and the schema are not the same.

To run the UI tests, use `npm test`. To do a check of the types, use `npm run typecheck`.
To do the type check, the lint and the tests together, use `npm run check`.

The replay demo is the same UI. It does not use the API. It replays the Runs in `ui/public/data/runs/`.
The `pages` workflow deploys it to GitHub Pages. Start it manually, after real Runs are recorded (#72).
Before the first deploy, set Settings → Pages → Source to GitHub Actions. The deploy replaces the prototype site.

| Command | Result |
|---|---|
| `npm run build:demo` | The demo build (`VITE_DEMO=1`) in `dist/`, for `/business-survival-agent/` |
| `npm run test:e2e` | The Playwright tests on the demo build: the replay and the map. Install the browser first with `npx playwright install chromium`. |
| `npm run export-demo` | Runs each question in `scripts/demo-questions.json` on the local API and saves the Runs and `index.json`. Start the API first. |

### Run the UI with mocks

`scripts/mock_api.py` starts the real API and harness with stub MCP servers and a scripted model.
You do not need Ollama, Docker or the MCP servers. Each question gets the same made-up café answer.

```
uv run python scripts/mock_api.py
```

Then start the UI in a second terminal (see "Run the UI").

### Run the tests

The tests use a fake chat model and stub MCP servers.
You do not need Ollama or a database.

```
uv run pytest
```

The `chicago-data-mcp` tests are the exception: they need a real Postgres.
Start the test database, on port 5436. The tests reset its schema and load
`chicago_data_mcp/sql/` fresh each run. To use another database, set `TEST_DATABASE_URL`, but
never to the real one on port 5435: the tests delete all its data.

```
docker compose -f docker-compose.test.yml up -d --wait
uv run pytest tests/chicago_data_mcp_server
```

### Check the tests with mutations

Mutation testing makes small changes to the code and runs the tests on each one.
A change that no test notices is a survivor: it shows a gap in the tests.
Stryker does this for `ui/src/`, and mutmut for `harness/`. The other Python packages are not set up for it.

| Command | Result |
|---|---|
| `npm run test:mutation` in `ui/` | Tests the lines that your branch changed. Writes the report to `ui/reports/mutation/` |
| `npm run test:mutation -- src/run/geo.ts` in `ui/` | Tests all of a file or folder |
| `uv run python scripts/mutate_diff.py` | Tests the functions that your branch changed, and shows each survivor |
| `uv run python scripts/mutate_diff.py harness/_internal/guards.py` | Tests all the functions in a file |

Do not run the two tools at the same time. They use most of the processor, thus tests can time out.
These runs can take minutes, thus the pre-commit hook and CI do not do them.

### Run the evals

The evals ask the agent about real past Openings and compare each answer with the real outcome ([#31](https://github.com/GiorgosPap/business-survival-agent/issues/31)).
They run on your computer, not in CI. You cannot run them yet: they need these parts, which are not built.

| Part | Used for |
|---|---|
| `data/out/openings.parquet` ([#32](https://github.com/GiorgosPap/business-survival-agent/issues/32)) | The eval sets and the real outcomes |
| `data/out/features.parquet` ([#33](https://github.com/GiorgosPap/business-survival-agent/issues/33)) | The L1 ablation |
| `score_openings` in `models-mcp` ([#56](https://github.com/GiorgosPap/business-survival-agent/issues/56)) | The Survival Probability. Set `MODELS_MCP_URL`. |
| `evals.models` ([#33](https://github.com/GiorgosPap/business-survival-agent/issues/33)) | The model metrics, H1 and the Lookalike AUC |

1. Make the eval sets one time, and commit them: `uv run python -m evals.build_sets`.
2. Try the eval on 50 Openings: `uv run python -m evals.agent --set dev-50`. The result is `reports/agent-dev-50.md`.
3. Start the real eval on 500 Openings: `uv run python -m evals.agent`. It takes approximately 17 hours. If it stops, start it again: it continues.
   After three failures in a row that look like an outage, it stops itself.
4. Label 150 answers: `uv run python -m judge.label`. The judge does not run before you complete this step.
5. Do step 3 again. The judge runs, and the result is `reports/agent.md` and `reports/agent.json`.

`evals/cache/` keeps the completed work. A different prompt, model or budget starts new work.
A new `models-mcp` model or new data does not start new work. In that case, remove `evals/cache/` first.
To try a different judge, set `JUDGE_MODEL`. To try a different version of its prompt, set `JUDGE_PROMPT_VERSION`.
Then do step 3 again. Only the judge runs again: the agent Runs and your labels stay.

To change the judge prompt:

1. Copy the file of the last version in `judge/prompts/`, for example `judge_v1.py` to `judge_v2.py`. Change the text in the copy.
2. Add the version to `VERSIONS` in `judge/prompts/__init__.py`, and its hash to `tests/test_judge.py`.
3. To make it the default, change `judge_prompt_version` in `judge/config.py`.

Do not change the text of a version that is in use. A test fails if you do.

The thinking and temperature settings of the evals apply only to Ollama models.

### The pre-commit hook

`npm install` in `ui/` turns on the hook in `.githooks/`. To turn it on without that, use
`git config core.hooksPath .githooks`. The hook must take less than 3 seconds, thus it runs all the checks
at the same time. The hook does not run the tests. CI runs them.

The hook examines the staged version of the files, not the version on the disk. It shows only the checks that fail.

| Check | Runs when you stage | Examines |
|---|---|---|
| `scripts/check_file_size.py`: a file must not be more than 5,000 tokens (bytes / 4) | A text file, but not `PLAN.md`, generated files or recorded data | The staged files |
| `ruff format --check`. To format a file, use `uv run ruff format <file>` | A Python file | The staged files |
| `ruff check` and `lint-imports` | A Python file or `pyproject.toml` | All Python code |
| Biome, only for the format. To format a file, use `npm run format -- <file>` in `ui/` | Code, CSS or JSON in `ui/` | The staged files |
| Oxlint | Code, CSS or JSON in `ui/`, or `contracts/ts/` | All of `ui/` |
| The TypeScript type check | Code, CSS or JSON in `ui/`, or `contracts/ts/` | The files that `ui/tsconfig.json` includes |

In a merge, the files that come unchanged from the other branch do not start a check.

### Package structure

Each Python package is a deep module: much behaviour behind a small interface.

```
harness/
  __init__.py      entry point: Harness, Config, Answer
  harness.py       the Harness class: one Run from start to end
  config.py        the settings
  structured.py    one LLM call outside a Run, with a JSON reply
  tracing.py       the export to Langfuse
  evidentrace.py   the export to Evidentrace
  comparators/     the figure checks
  agent/           the graph, its steps, the prompts and the answer; only harness/ can import it
  _internal/       private: tools that the other files use, such as budgets, retries and MCP
tests/             outside the packages, so it uses only entry points
```

1. A folder that starts with `_` is private to its package. Files in it do not need the `_`.
2. Put shared private code in `_internal/`. Add `_internal/` only when a package has several private files. Give a large idea a folder with its name, such as `agent/`.
3. Other packages and tests must not import `harness.agent`. They get what they need from `harness`.
4. Tests import only entry points, the same as other callers.
5. The parts of a package must not import each other in a cycle. `agent` imports `_internal`, thus `_internal` must not import `agent`.

This is the layout of LangGraph: folders with clear names, and one `_internal/` folder.

To check the rules, use `uv run lint-imports`. CI does this check too.
The check does not find cycles between two packages, or `importlib.import_module("...")` strings.

### Run chicago-data-mcp

```
scripts/db.sh
uv run python -m chicago_data_mcp.main
```

Only Postgres runs in Docker. `chicago-data-mcp` runs on the host, on port 8001.

`scripts/db.sh` starts Postgres on port 5435. If the database is empty, it loads the real business licences.
It downloads them first if `data/raw/` has no snapshot.

To get newer data, download a new snapshot and replace all the rows in the tables:

```
uv run python -m data.ingest
uv run python -m data.build
```

`data.ingest` writes to `data/raw/`, which git ignores.
Set `SOCRATA_APP_TOKEN` if the portal limits your requests.

To delete the database and make it again, use `docker compose down -v`, then `scripts/db.sh`.
Do this also when `chicago_data_mcp/sql/schema.sql` changes: Postgres runs it only on an empty database.
This does not delete `data/raw/`.
