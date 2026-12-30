## Agent skills

### Issue tracker

Issues live in GitHub Issues for `GiorgosPap/business-survival-agent`, managed with the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

The default five-role vocabulary (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.

### Agent workflows

Labels on issues and pull requests start agents in GitHub Actions. Before you change a workflow or a prompt, see `docs/agents/agent-workflows.md`.

### Package structure

Packages are deep modules: code in `_internal/` or another underscore folder is private to its package. See [README.md](README.md#package-structure) before adding or importing one.


# Output & Cognitive Load Rules
- **Lead with the answer.** Start every reply with a 1-sentence bold summary or the exact command/diff needed.
- **No conversational padding.** Skip intros ("Sure, I can help..."), narration of obvious tool calls, and closing summaries.
- **Strict chunking.** Never write paragraphs longer than 3 lines. Use scannable bullet points with **bolded lead-ins**.
- **Visual structure.** Use Markdown tables for trade-offs and ASCII flowcharts for architecture or data flow.
- **Minimal code comments.** Only comment *why* a non-obvious hack exists; never narrate *what* the code is doing.
- **Ask before sprawling.** When planning refactors touching 3+ files, output a 5-bullet plan first and wait for my "go" before editing.


## Verification checks

Do these checks in this order before you report a change as complete. Do the set for each language that you changed.

Python, from the root:

1. `uv run ruff check`
2. `uv run lint-imports`
3. `uv run pytest` (first start the test database: `docker compose -f docker-compose.test.yml up -d --wait`)
4. `uv run python scripts/mutate_diff.py`, for a change in `harness/`

UI, from `ui/` with Node 22:

1. `npm run typecheck`
2. `npm run lint`
3. `npm test`
4. `npm run test:mutation`, for a change in `ui/src/`

Or run the first three UI checks with `npm run check`.

Step 4 changes your code in small ways and runs the tests on each change. A survivor is a change that no test noticed. For each survivor on a line that you wrote, improve the test, or say in your report why you accept it.

### About agent-browser

agent-browser lets you drive a real browser through the app from the
terminal: open a page, click, and read the DOM back. Use it to check a change
that `typecheck` and `test` cannot see, and to answer a question about the
page yourself rather than asking the person you are working for. See
`docs/agents/agent-browser.md`.

