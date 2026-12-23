---
name: business-survival-agent-stack
description: Bring up the local stack (Postgres, MCP servers, Ollama, API, UI) so a real Run can execute. Use before a live Run, recording demo runs, or checking which pieces are up; also to tear the stack down.
---

Reuse every piece that is already up, start the ones that are not, verify each one, and report a status table. The stack is half-built while v1 is in progress: a piece that is not built yet is a normal result, reported, not fixed. If the user only asks what is up, do steps 1, 2 and 4 and start nothing.

The ports and model names live in `harness/config.py` (`SERVER_URLS`, `DEFAULT_MODEL`, `<ROLE>_MODEL` / `<SERVER>_URL` overrides). Read them there each time; they are the source of truth. Run every command from the repo root.

## 1. Preflight

Check `uv`, `docker` and `ollama` with `command -v`. A missing tool is the user's to install: give them the `! brew install <tool>` line and continue with the pieces that do not need it.

Done when every tool is either present or reported as missing.

## 2. See what is already up

```
docker ps -a --filter ancestor=postgis/postgis:16-3.4 --format '{{.Names}} | {{.Status}} | {{.Ports}}'
curl -s localhost:11434/api/tags
for pid in $(pgrep -f 'api\.main:app|chicago_data_mcp\.main|bin/vite'); do
  echo "$(ps -o pid=,lstart=,command= -p $pid) cwd=$(lsof -a -p $pid -d cwd -Fn | sed -n 's/^n//p') $(lsof -a -nP -p $pid -iTCP -sTCP:LISTEN -Fn | grep '^n')"
done
lsof -nP -iTCP:8000 -iTCP:8001 -iTCP:5173 -sTCP:LISTEN
```

- **An answer on a port does not prove it is ours.** Another project's Vite often holds 5173. A listener is ours only when its cwd or command is in this repo; for a Docker listener, check the container name.
- **Our API and UI can be on any port** (for example 8010 and 5180), so look for the processes, not only the default ports.
- **Reuse** a piece that is ours and up. Do not start a second copy.
- **Old code:** if one of our Python servers started before the last commit to its code (`git log -1 --format=%cd -- <paths>`; for the API: `api agent harness contracts`, for the MCP server: `chicago_data_mcp contracts`), it may run old code. Report it and offer a restart.
- **Never stop a process you did not start** unless the user asks.

Done when each piece is known to be ours and up, down, or blocked by another process on its port.

## 3. Start what is down, in order

Long-running processes go in `run_in_background` Bash calls, never foreground. Start a piece only after the one before it is verified, because each depends on the earlier ones.

| Piece | Start | Up when |
|---|---|---|
| Postgres | `docker start bsa-poc-pg` if that container exists: it holds the real data. If not, `docker compose up -d postgres` | `docker exec <container> pg_isready -U postgres -d chicago` succeeds |
| `chicago-data-mcp` | `uv run python -m chicago_data_mcp.main` | `localhost:8001/mcp` answers any HTTP code |
| Ollama | `ollama serve` if `curl -s localhost:11434/api/tags` fails | the role models (see Models) are in `ollama list` |
| `places-mcp`, `models-mcp` | their own entry point, once the package exists | the server URL answers any HTTP code |
| API (`api/`) | see below | its log says `Uvicorn running on` |
| UI (`ui/`) | `npm install` once, then `npm run dev` in `ui/`, on the Node version in `ui/.nvmrc` | the URL that Vite prints answers 200, and `<that URL>/api/openapi.json` answers 200 through the proxy |

API with the small model:

```
GATHER_FACTS_MODEL=ollama:qwen3.5:4b WRITE_ANSWER_MODEL=ollama:qwen3.5:4b WRITE_ANSWER_REASONING=false \
  uv run uvicorn api.main:app --factory --port 8000
```

"Answers any HTTP code": `curl -s -o /dev/null -w '%{http_code}' <url>` prints anything but `000`. An MCP endpoint answers a bare GET with a 4xx, and that counts as up.

Gotchas:

- **Models:** use `qwen3.5:4b` with the three variables above, unless the user asks for another model. Without them the harness uses `DEFAULT_MODEL`, which may not be installed. `ollama pull` is a download of several GB: ask first.
- **API port:** wait for the log line, not for an HTTP answer. If the port is taken, uvicorn exits while the other process answers. Use a free port and start the UI with `API_URL=http://localhost:<port>`.
- **UI port:** if 5173 is taken, Vite moves to the next free port. Give the user the URL Vite prints, never an assumed 5173.
- **One UI per checkout:** Vite refuses to start a second dev server for `ui/`. Reuse the one that runs. `ps eww -o command= -p <pid> | tr ' ' '\n' | grep '^API_URL='` shows which API it calls (none: port 8000); start the API on that port.
- **Do not run a plain `docker compose up`** while `bsa-poc-pg` or a local `chicago-data-mcp` runs: ports 5432 and 8001 clash. Never remove `bsa-poc-pg`.
- **`bsa-poc-pg` keeps its data under `/private/tmp`**, so a reboot or a temp clean-up can delete it. If it then does not start or is empty, use `docker compose up -d postgres` and `uv run python -m data.build`.
- **Is there data?** `docker exec <container> psql -U postgres -d chicago -Atc 'select count(*) from businesses'`. About 249,000 is the real data. If it is 0, report "up and empty" and offer `uv run python -m data.build` (it loads the newest snapshot in `data/raw/`; it replaces every row). With no snapshot, `uv run python -m data.ingest` comes first.
- **A Run needs only `chicago-data-mcp`.** The harness connects to the servers in `SERVER_URLS` plus those with a `<SERVER>_URL` variable, and offers the model only the tools they serve. Every connected server must be up and match `CONTRACT_VERSION`, or every Run fails.
- **Without `models-mcp`** a street history question gets an answer, and "will it survive?" gets a refusal. That is expected.
- **The UI needs Node 22.** The default `node` can be older, and Vite does not start on it. Prepend the `.nvmrc` version's `bin` from `~/.nvm/versions/node/` to `PATH` in the same Bash call. If that version is not installed, report **missing tool** with `! nvm install 22`.
- **The UI is up without the API**, but every Ask fails with "Could not reach the agent". Start the UI after the API.
- **Langfuse and Evidentrace are optional.** For Langfuse traces, use `uv run --env-file .env`; the harness does not read `.env` itself. Neither one blocks a Run.

Done when every row has a verified state: **up**, **missing tool**, **not built**, or **failed** (with the last log lines).

## 4. Report

One table, with one row per piece: state (and whether it was reused or started), URL, and the next action for anything that is not up. Then two lines: the UI link, and whether a Run can execute now, for which questions, and what blocks the rest.

## Tear down

Stop only what you started: the background `uvicorn`, `npm run dev`, MCP server and `ollama serve` processes, and `docker stop bsa-poc-pg` if you started it (`docker compose down` if you used compose; add `-v` only when the user asks to wipe the data). Report the pieces that were already up and ask before stopping them. Confirm that each port you used no longer answers.
