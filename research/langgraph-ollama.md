# LangGraph and `init_chat_model` on Ollama Qwen3 (and the Gemma3 judge)

Research for issue #10 (map: #2). Checked on **2026-12-03** against source code at HEAD and official docs. Nothing was run against a live Ollama; every claim is read from code, docs or issue threads, and inferences are marked as such.

**Versions current on 2026-12-03 (PyPI / GitHub releases):** `langchain` 1.5.2, `langgraph` 1.2.25, `langchain-ollama` 1.2.0, `ollama` (Python) 0.6.4, `langgraph-checkpoint-postgres` 3.2.1, `langgraph-checkpoint-sqlite` 3.1.3, `langfuse` 5.3.0, `langchain-mcp-adapters` 0.3.2 (no longer maintained), Ollama server v0.40.19 (v0.40.20 tagged).

## TL;DR

1. **`init_chat_model("ollama:qwen3:14b")` works as written.** It splits only on the first `:`, so the provider is `ollama` and the model is `qwen3:14b`. It returns a `ChatOllama`.
2. **The `qwen3:14b` / `qwen3:32b` library models are the weak spot, not LangChain.** They are a year old, they still use a Go-template prompt path, and two open Ollama bugs hit tool calling on that path. One bug renders tool definitions as Go structs instead of JSON. The other silently drops a turn that contains a hallucinated tool name. The newer `qwen3.5` / `qwen3.6` / `qwen3.8` library models use Ollama's built-in renderer and parser and avoid that path. Either pin one of those or run Ollama with `OLLAMA_GO_TEMPLATE=false`. Measure before choosing.
3. **Structured output is solid.** `ChatOllama.with_structured_output` defaults to `method="json_schema"`. That sends the JSON Schema as Ollama's `format`, which becomes a sampling grammar in llama-server. It is model-agnostic, so it also works for Gemma3. Since Ollama v0.34.4 the grammar is applied only *after* the thinking block, so Qwen3 can think and then emit schema-valid JSON in a single request.
4. **Ollama ignores `tool_choice`.** `ChatOllama.bind_tools` drops it, so `method="function_calling"` and LangChain's `ToolStrategy` cannot force a call. Use `json_schema` for structured output, and keep `format` and `tools` in separate calls.
5. **Thinking is on by default** when `think` is unset and the model supports it. `ChatOllama(reasoning=None)` then silently discards the reasoning. Set `reasoning=False` for the tool-caller and decide explicitly for the final answer.
6. **Ollama's default context is 4k** on machines with less than 24 GiB of VRAM. Set `num_ctx` explicitly, because an agent with tool schemas will overflow 4k.
7. **Checkpointing:** use `langgraph-checkpoint-postgres` (`PostgresSaver` / `AsyncPostgresSaver`) on the project's existing Postgres. Resume with `invoke(None, config)` on the same `thread_id`. The default durability is `"async"`; use `"sync"` if a crash must never lose a step.
8. **MCP:** `langchain-mcp-adapters` is no longer maintained. Its successor is `langchain.mcp` (`MCPAdapter`, installed with `langchain[mcp]`, built on FastMCP, still in beta).
9. **Langfuse:** Python SDK v5 is OpenTelemetry-native, and `from langfuse.langchain import CallbackHandler` traces LangGraph. SDK v5 needs a self-hosted server ≥ v4.59.0. The raw OTLP endpoint (`/api/public/otel`, HTTP only, no gRPC) needs ≥ v3.22.0.
10. **Gemma3 27B judge:** structured output works through `format`/JSON schema. **There is no tool calling** (the template has no tools section, so a tools request is rejected) and there is no thinking mode. `gemma4` now exists on Ollama with tools and thinking.

## 1. `init_chat_model` with Ollama

- Provider parsing: `_parse_model` checks whether the text before the first `:` is a built-in provider. If it is, the provider is that text and the model is the rest, re-joined with `:`. So `ollama:qwen3:14b` gives `("ollama", "qwen3:14b")`. Source: [`langchain_v1/langchain/chat_models/base.py` `_parse_model`](https://github.com/langchain-ai/langchain/blob/master/libs/langchain_v1/langchain/chat_models/base.py) (lines ~614–623 at HEAD).
- `"ollama"` maps to `langchain_ollama.ChatOllama`, in the same file (line ~92). It falls back to `langchain-community` only if `langchain-ollama` is missing.
- Extra kwargs (`temperature`, `num_ctx`, `reasoning`, `keep_alive`, …) pass through to `ChatOllama`. Use `configurable_fields` / `config_prefix` to swap the model at runtime for the eval matrix (docstring in the same file).

## 2. Qwen3 tool calling on Ollama

### How it is wired

- `ChatOllama.bind_tools` converts tools with `convert_to_openai_tool`. **`tool_choice` "is currently ignored as it is not supported by Ollama."** Source: [`langchain_ollama/chat_models.py`](https://github.com/langchain-ai/langchain/blob/master/libs/partners/ollama/langchain_ollama/chat_models.py) `bind_tools`. Ollama's own OpenAI-compatibility doc also lists `tool_choice` as unsupported ([docs/api/openai-compatibility.mdx](https://github.com/ollama/ollama/blob/main/docs/api/openai-compatibility.mdx)).
- Tool-call arguments go through a "band-aid" parser. It tries `json.loads`, then `ast.literal_eval`, and unwraps string-encoded nested JSON ([ollama#6155](https://github.com/ollama/ollama/issues/6155)). It raises `OutputParserException` on garbage. Each call gets a fresh `uuid4` id, because Ollama does not return ids. Source: `_parse_arguments_from_tool_call` / `_get_tool_calls_from_response` in the same file.
- Ollama documents single, parallel and multi-turn tool calling with `qwen3`, including `think=True` alongside `tools` ([docs/capabilities/tool-calling.mdx](https://github.com/ollama/ollama/blob/main/docs/capabilities/tool-calling.mdx)).

### Which prompt path `qwen3:14b` / `qwen3:32b` actually use

- The registry config for `qwen3:14b` and `qwen3:32b` has **no `renderer` and no `parser`** (Q4_K_M). Prompts therefore come from the Modelfile Go template, and tool calls are parsed by Ollama's generic `tools.Parser`. Source: registry manifests/config blobs (`registry.ollama.ai/v2/library/qwen3/manifests/14b`), and `parserNameForModel` in [`server/routes.go`](https://github.com/ollama/ollama/blob/main/server/routes.go).
- The `qwen3:14b` template injects tools as `{"type": "function", "function": {{ .Function }}}`. It uses the `/think` and `/no_think` soft switches on the last user turn, plus an empty `<think></think>` block when thinking is off. Its default params are `temperature 0.6, top_k 20, top_p 0.95` (the "thinking" settings).
- By contrast, `qwen3.5:27b`, `qwen3.6:27b` and `qwen3.8:27b` declare `renderer: qwen3.5|qwen3.8` and `parser: qwen3.5`, and require Ollama ≥ 0.30.0 or ≥ 0.32.12. Those models bypass the Go template. They are listed on [ollama.com/search?q=qwen3](https://ollama.com/search?q=qwen3) with vision, tools and thinking; `qwen3` itself was last updated about a year ago ([ollama.com/library/qwen3](https://ollama.com/library/qwen3)).

### Known failure modes (open or recent)

| Issue | Status | What happens | Relevance |
|---|---|---|---|
| [ollama#14601](https://github.com/ollama/ollama/issues/14601) | open (last activity 2026-10) | With `tools` passed via `/api/chat`, the Qwen3 Go template renders each tool's function as a **Go struct, not JSON** (`{get_weather Get the current … {object [city] …}}`). Root cause: `templateToolFunction` has no JSON `String()`. It is still true at HEAD ([`template/template.go`](https://github.com/ollama/ollama/blob/main/template/template.go) ~l.419). Also affects qwen2.5. | **Directly hits `qwen3:14b`/`32b`.** The model sees degraded tool schemas. |
| [ollama#19377](https://github.com/ollama/ollama/issues/19377) | closed 2026-10-29 (explained, not fixed) | On the default Go-template path, a qwen3 turn whose tool call names a tool that is not in the list is **silently dropped**: empty content, `tool_calls: null`, but `eval_count > 0`. With `OLLAMA_GO_TEMPLATE=false` (llama.cpp Jinja path), llama-server constrains the output to the listed tools via a JSON schema, so the same request parses. Reproduced with `qwen3:14b` on v0.40.13. | The harness must treat "empty content + no tool calls + eval_count > 0" as a failure and retry. |
| [ollama#10976](https://github.com/ollama/ollama/issues/10976) | open; fix PR [#16758](https://github.com/ollama/ollama/pull/16758) open | `think` on (or unset, so auto-on) + `tools` (+ `format`) can leave everything in the thinking trace and produce **empty content and no tool call**. | Turn thinking off for the tool-caller. |
| [ollama#14570](https://github.com/ollama/ollama/issues/14570) | open; fix PR [#14835](https://github.com/ollama/ollama/pull/14835) open | A tool call truncated by `num_predict` or the context limit gives an HTTP 500, or on newer versions an early close with `done:false`. | Set `num_predict`/`num_ctx` generously; retry on 5xx. |
| [langchain#36349](https://github.com/langchain-ai/langchain/issues/36349) | open | Agents "silently fail to deal with structured responses when models forget to make a tool call". | This is what `ToolStrategy` looks like on Ollama, where `tool_choice` cannot force the call. |

`OLLAMA_GO_TEMPLATE` exists and defaults to `true`: "Enable Modelfile TEMPLATE based rendering when available" ([`envconfig/config.go`](https://github.com/ollama/ollama/blob/main/envconfig/config.go)).

**Inference (not tested):** for `qwen3:14b`/`32b`, `OLLAMA_GO_TEMPLATE=false` probably fixes both #14601 and #19377 at once, because the model's own Jinja template serialises tools correctly and llama-server constrains tool names. A move to `qwen3.5`/`3.6`/`3.8` should avoid them too. Both should be checked in the M2 end-to-end run by measuring the tool-call failure rate.

## 3. Structured output and JSON-schema enforcement

- **Ollama `format`:** `"json"` or a JSON Schema object. The schema is enforced at sampling time: Ollama passes it to llama-server as `json_schema`, and `"json"` becomes a JSON grammar. Source: [`llm/llama_server.go`](https://github.com/ollama/ollama/blob/main/llm/llama_server.go) (`Completion`); docs: [structured-outputs.mdx](https://github.com/ollama/ollama/blob/main/docs/capabilities/structured-outputs.mdx). The docs advise also putting the schema in the prompt and using temperature 0. **Ollama Cloud does not support structured outputs.**
- **Thinking + format:** commit [`2ff052b7`](https://github.com/ollama/ollama/commit/2ff052b781083f0b1bf0917c4349a823053fc0f0) (2026-09-15, first released in **v0.34.4**, 2026-09-23) wraps the schema grammar so that "the text before a closing string [is] unconstrained and requires the format after it". On qwen3 0.6B the thinking was byte-identical with and without a format. Before that, a thinking model asked for a format could not think first.
- **`ChatOllama.with_structured_output`:** methods are `json_schema` (**default since langchain-ollama 0.3.0**, uses `format`), `function_calling` (bind_tools plus a tools parser; not forced, see above) and `json_mode` (`format="json"`, schema only in the prompt). Pydantic schemas are validated by `PydanticOutputParser`, while dict and TypedDict schemas are only JSON-parsed. `include_raw=True` returns `{raw, parsed, parsing_error}` instead of raising, which is the hook for the harness's repair loop. `strict` is accepted and dropped. Source: `with_structured_output` in [`chat_models.py`](https://github.com/langchain-ai/langchain/blob/master/libs/partners/ollama/langchain_ollama/chat_models.py).
- **`create_agent(response_format=…)`:** chooses `ProviderStrategy` only if the model's profile says `structured_output`, or the name matches a hard-coded list of OpenAI-style names. `ChatOllama` ships no profile, so **Ollama models get `ToolStrategy`**: an extra "respond with this schema" tool that the model must remember to call. Source: `_supports_provider_strategy` / `FALLBACK_MODELS_WITH_STRUCTURED_OUTPUT` in [`langchain_v1/langchain/agents/factory.py`](https://github.com/langchain-ai/langchain/blob/master/libs/langchain_v1/langchain/agents/factory.py).
- **Recommendation:** do not ask one call for both tools and a schema. In the graph, run the tool loop with `bind_tools` (no `format`). Then run a separate final node with `with_structured_output(Schema, method="json_schema", include_raw=True)`, followed by Pydantic validation and repair. Ollama's `format` constrains the entire post-thinking output, so a tool call cannot also be emitted in the same response (inference from `Completion`; consistent with the empty output in #10976, whose repro combined `format`, `tools` and `think`).

## 4. Thinking mode

- **Ollama:** `think` is `true`, `false`, a level string, or `null`. When `think` is unset and the model has the thinking capability, the chat handler sets it to `true` ([`server/routes.go`](https://github.com/ollama/ollama/blob/main/server/routes.go) `ChatHandler`: `if req.Think == nil && thinking == nil { req.Think = &api.ThinkValue{Value: true} }`). Reasoning is returned separately as `message.thinking` ([thinking.mdx](https://github.com/ollama/ollama/blob/main/docs/capabilities/thinking.mdx)). Asking a model without that capability for `think:true` returns 400 "does not support thinking".
- **`ChatOllama(reasoning=…)`:** maps to `think`. With `True`, the trace lands in `AIMessage.additional_kwargs["reasoning_content"]` and is sent back to Ollama as `thinking` on later turns. With `None` (the default), `think` is unset, so Ollama enables thinking for Qwen3. LangChain then only keeps `thinking` when `reasoning` is truthy, so **the reasoning tokens are generated (cost and latency) and then thrown away**. The docstring's claim that `<think>` tags appear in `content` predates Ollama's separate `thinking` field. With `False`, thinking is off; the Qwen3 template adds `/no_think` and an empty think block. Source: `_iterate_over_stream` / `_convert_messages_to_ollama_messages` in [`chat_models.py`](https://github.com/langchain-ai/langchain/blob/master/libs/partners/ollama/langchain_ollama/chat_models.py).
- **Qwen guidance** ([Qwen/Qwen3-14B model card](https://huggingface.co/Qwen/Qwen3-14B)): thinking mode uses `T=0.6, TopP=0.95, TopK=20, MinP=0`; non-thinking mode uses `T=0.7, TopP=0.8, TopK=20, MinP=0`. "DO NOT use greedy decoding" (it causes repetitions), which conflicts with the plan's wish for deterministic evals; rely on the replay cache instead of temperature 0. Multi-turn history "should only include the final output part" (no thinking). Native context is 32,768 tokens, with YaRN up to 131k. Qwen recommends Qwen-Agent for agentic use.
- **Suggested settings:** `tool_caller` → `reasoning=False`, non-thinking sampling. `final_answer` → decide `reasoning=True` vs `False` by eval; if `True`, keep `reasoning_content` out of the history the agent sees.

## 5. Context length (a silent failure)

Ollama defaults to **4k context below 24 GiB VRAM**, 32k for 24–48 GiB and 256k at 48 GiB or more. Agents "should be set to at least 64000 tokens" ([docs/context-length.mdx](https://github.com/ollama/ollama/blob/main/docs/context-length.mdx)). Set `ChatOllama(num_ctx=…)` (≤ 40K for `qwen3:14b`/`32b` per the library page) or `OLLAMA_CONTEXT_LENGTH`. Check with `ollama ps`.

## 6. LangGraph checkpointers and resume

- **Packages** ([checkpointers doc](https://docs.langchain.com/oss/python/langgraph/checkpointers)): `InMemorySaver` (in `langgraph-checkpoint`), `langgraph-checkpoint-sqlite` (`SqliteSaver` / `AsyncSqliteSaver`, "experimentation and local workflows"), `langgraph-checkpoint-postgres` (`PostgresSaver` / `AsyncPostgresSaver`, production; it is what LangSmith uses), plus MongoDB and Cosmos DB. Async graphs need the async savers.
- **Postgres gotchas** ([checkpoint-postgres README](https://github.com/langchain-ai/langgraph/tree/main/libs/checkpoint-postgres)): call `.setup()` once. Hand-made psycopg connections need `autocommit=True` and `row_factory=dict_row`. `ShallowPostgresSaver` is deprecated. Keep `thread_id` < 255 chars. **Security:** set `LANGGRAPH_STRICT_MSGPACK=true` or pass `allowed_msgpack_modules`, so that checkpoint deserialisation cannot execute code if the DB is compromised. `pickle_fallback` is off by default. `EncryptedSerializer.from_pycryptodome_aes()` (key from `LANGGRAPH_AES_KEY`) encrypts stored state.
- **Resume semantics** (same doc):
  - `graph.invoke(None, config)` with the same `thread_id` retries unfinished work after an error. Nodes that already succeeded in the failed super-step are not re-run ("pending writes").
  - `graph.invoke(Command(resume=value), config)` answers an `interrupt()`. **The interrupted node restarts from its beginning**, so side effects before `interrupt()` must be idempotent. This matters for the optional human-approval step.
  - Replay or fork from a past `checkpoint_id` re-runs later nodes, **including LLM calls**. The replay cache keyed by input hash is still needed for determinism.
  - `get_state_history`, `update_state(…, as_node=…)` (creates a new checkpoint; goes through reducers).
- **Durability:** `durability="exit" | "async" | "sync"`, default **`"async"`** ([`langgraph/pregel/main.py`](https://github.com/langchain-ai/langgraph/blob/main/libs/langgraph/langgraph/pregel/main.py)). `"async"` carries "a small risk of loss on crash"; `"sync"` persists before the next step.
- **Fit for this project:** reuse the existing Postgres (one more schema) with `AsyncPostgresSaver` under FastAPI/SSE. SQLite is fine for notebooks and CI.

## 7. MCP client: `langchain-mcp-adapters` → `langchain.mcp`

- The repo README now says: "**This repository is no longer actively maintained.** MCP support has moved into LangChain under the `langchain.mcp` namespace. Please migrate to `langchain[mcp]`." The last release was 0.3.2 on 2026-08-06 ([langchain-mcp-adapters](https://github.com/langchain-ai/langchain-mcp-adapters)).
- **New API** ([migration guide](https://docs.langchain.com/oss/python/migrate/langchain-mcp-adapters); source [`langchain_v1/langchain/mcp`](https://github.com/langchain-ai/langchain/tree/master/libs/langchain_v1/langchain/mcp)): `uv add "langchain[mcp]"` (≥ 1.4.0; pulls in `fastmcp>=4.0.11,<5`). Then:
  `async with MCPAdapter({"mcpServers": {"chicago-data": {"command": …, "args": […]}, "places": {"url": "http://…/mcp"}}}) as a: tools = await a.list_tools()`.
  The transport is inferred from each entry (stdio for command/args, Streamable HTTP for a url). SSE is deprecated and WebSocket is unsupported.
- **Behaviour:** each tool opens its own session per call (stateless). An MCP `isError=True` becomes `ToolMessage(status="error")`, so the model can self-correct; transport failures raise. Tool names are auto-prefixed with the server name for multi-server configs. Interceptors are replaced by LangChain's `@wrap_tool_call` middleware, which is useful for the harness's budgets and logging. Elicitation goes through LangGraph `interrupt()`. Prompts, resources, sampling and roots are **not supported yet**. Importing the namespace emits a `LangChainBetaWarning`.
- The tools are ordinary `BaseTool`s, so they work with `ChatOllama.bind_tools` and `ToolNode` like any other. The Qwen3 tool-calling caveats in §2 still apply.

## 8. Tracing: OpenTelemetry and Langfuse

- **Python SDK v5** is current ("Python SDK v5 … JS/TS SDK v6"). It is "based on OpenTelemetry" and "automatically sets up OpenTelemetry when initializing the client". By default it exports Langfuse and GenAI/LLM spans; customise with `should_export_span`. **Self-hosted compatibility: server ≥ v4.59.0** ("uses only the v4 Public API"). Source: [Langfuse SDK overview](https://langfuse.com/docs/observability/sdk/overview).
- **LangChain/LangGraph** ([integration doc](https://langfuse.com/integrations/frameworks/langchain)): `from langfuse.langchain import CallbackHandler` and pass `config={"callbacks": [handler]}` to the compiled graph. Env vars are `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` and `LANGFUSE_BASE_URL` (point this at the self-hosted instance). Set session, user and tags with `metadata={"langfuse_session_id": …, "langfuse_user_id": …, "langfuse_tags": […]}` or `propagate_attributes(...)`. Call `get_client().flush()`/`shutdown()` in short-lived processes such as CLI eval runs. Each top-level invoke is one trace; wrap several invokes in an enclosing observation to group them. SDK v5 requires `langchain-core>=1`.
- **Raw OTLP** ([OpenTelemetry doc](https://langfuse.com/integrations/native/opentelemetry)): endpoint `/api/public/otel` (or `/api/public/otel/v1/traces`), Basic auth `base64(pk:sk)`, plus header `x-langfuse-ingestion-version=4` for real-time display (otherwise up to 10 min delay). **OTLP over HTTP (JSON or protobuf) only; no gRPC.** Maps GenAI semconv, OpenInference and `llm.*` attributes. Needs self-hosted ≥ v3.22.0. The MCP servers and FastAPI can export through this path, and their spans join the agent trace if trace context is propagated (inference; the doc says the SDK shares the OTEL context).
- **Ollama token counts** come back as `usage_metadata` (`prompt_eval_count` → input, `eval_count` → output) via `ChatOllama`, so Langfuse gets usage. Cost has to be configured per model in Langfuse, since local models have no price.

## 9. Gemma3 27B as judge

- **Library page** ([ollama.com/library/gemma3](https://ollama.com/library/gemma3)): only the **vision** tag (no tools, no thinking). `gemma3:27b` is 17 GB, Q4_K_M, 128K context, text and image input; QAT variant `27b-it-qat`. Defaults: `temperature 1, top_k 64, top_p 0.95`.
- **Template** (registry blob): user, system and assistant turns only. **System messages are folded into a user turn**, and there is no `.Tools` section, so Ollama does not give it the tools capability and a `tools` request is rejected ([`server/images.go`](https://github.com/ollama/ollama/blob/main/server/images.go) capability checks). `ChatOllama.with_structured_output(method="function_calling")` will therefore fail; **use the default `json_schema`**, which goes through the model-agnostic grammar.
- **Judge recipe:** `init_chat_model("ollama:gemma3:27b", temperature=0, num_ctx=…)`, then `.with_structured_output(JudgeScore, method="json_schema", include_raw=True)`, where `JudgeScore` is a Pydantic model with `score: Literal[1,2,3,4,5]` and `reason: str`. Put the rubric and schema in the prompt as well, as Ollama advises. Gemma has no `think` capability, so do not pass `reasoning=True` (400). If reasoning-before-score is wanted, add a `reason` field ordered *before* `score` in the schema (inference).
- **Alternatives worth knowing about:** `gemma4` (12b/26b/31b) is on Ollama with **tools + thinking + vision**, 256K context, and the built-in `gemma4` renderer/parser ([library page](https://ollama.com/library/gemma4)); it keeps a "different family" judge. Ollama ≥ v0.35 also ships "decision" models (`nimble`, `clef`) for yes/no, label and rubric-level scoring ([docs/capabilities/decision.mdx](https://github.com/ollama/ollama/blob/main/docs/capabilities/decision.mdx)). They are not evaluated here.

## 10. Implications for PLAN.md (for the M2 harness)

- Keep `init_chat_model` behind the config file. Pass `reasoning`, `num_ctx`, `num_predict`, `temperature`/`top_p`/`top_k` and `keep_alive` per role. `validate_model_on_init=True` fails fast if a model has not been pulled.
- **Model choice:** test `qwen3:14b`/`32b` under `OLLAMA_GO_TEMPLATE=false` against `qwen3.5:27b` / `qwen3.6:27b` / `qwen3.8:27b` (renderer path) on `dev-50`, and record the tool-call failure rate. The plan's model names are not wrong, but they are the oldest Qwen3 path on Ollama.
- **Harness checks** to count as failures and retry:
  - empty content with no tool calls and `eval_count > 0` (#19377 / #10976);
  - HTTP 500 or `done:false` (#14570);
  - `OutputParserException` from argument parsing;
  - `parsing_error` from `include_raw=True`;
  - tool names not in the registry.
- Structured output: a separate `json_schema` call, never `ToolStrategy` / `function_calling` on Ollama.
- Checkpointer: `AsyncPostgresSaver` + `LANGGRAPH_STRICT_MSGPACK=true`, `durability="sync"` for demo and approval flows. Make anything before an `interrupt()` idempotent.
- MCP: build on `langchain.mcp.MCPAdapter`, not `langchain-mcp-adapters`. Pin the versions, because the namespace is beta.
- Tracing: Langfuse self-hosted ≥ v4.59 + SDK v5 `CallbackHandler`. MCP servers export OTLP/HTTP to `/api/public/otel`.

## Open questions (need a live run)

1. Measured tool-call failure rate for `qwen3:14b` with and without `OLLAMA_GO_TEMPLATE=false`, compared with `qwen3.5`/`3.8` 27B.
2. Whether Ollama's think-then-format grammar (v0.34.4+) also applies on the Go-template path for `qwen3:14b`. The code sets `ThinkingClose` from the generic think-tag parser when `think` is true, but this was not observed live.
3. Gemma3 judge κ with vs. without a `reason`-first schema.
