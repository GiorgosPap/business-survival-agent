## Agent skills

### Issue tracker

Issues live in GitHub Issues for `GiorgosPap/business-survival-agent`, managed with the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

The default five-role vocabulary (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.

### Package structure

Packages are deep modules: code in `_internal/` or another underscore folder is private to its package. See [README.md](README.md#package-structure) before adding or importing one.


# Output & Cognitive Load Rules
- **Lead with the answer.** Start every reply with a 1-sentence bold summary or the exact command/diff needed.
- **No conversational padding.** Skip intros ("Sure, I can help..."), narration of obvious tool calls, and closing summaries.
- **Strict chunking.** Never write paragraphs longer than 3 lines. Use scannable bullet points with **bolded lead-ins**.
- **Visual structure.** Use Markdown tables for trade-offs and ASCII flowcharts for architecture or data flow.
- **Minimal code comments.** Only comment *why* a non-obvious hack exists; never narrate *what* the code is doing.
- **Ask before sprawling.** When planning refactors touching 3+ files, output a 5-bullet plan first and wait for my "go" before editing.

