# Agent workflows

A label starts an agent in GitHub Actions. The agent is Claude Code. The runner is a new machine for each run, thus it is the sandbox.

```
label ─► workflow ─► agent-setup ─► scripts/run_agent.py ─► claude ─► comment, commits or pull request
```

| Label | On | Result |
|---|---|---|
| `agent:explore` | One or more issues | A comment with findings on each issue. Duplicates are closed. An easy call gets `agent:implement`. All others get `needs-a-human`. |
| `agent:implement` | An issue | A draft pull request with `agent:review` |
| `agent:review` | A pull request | Fixes as commits, a verdict, and comments on lines. The pull request is then ready for a person. |
| `agent:implement-spec` | A spec issue | A queue of tickets, then one draft pull request with `agent:review` for each ticket |

Thus one label can take an issue to a reviewed pull request. A person always does the merge:

```
agent:explore ─┬─ easy call ──────────────────────────► agent:implement ─► agent:review ─► a person merges
               ├─ needs-a-human ─► a person decides ──► agent:implement
               └─ duplicate ─────► closed
```

An easy call has verified claims, one obvious solution and no open question. It is easy to undo, and it does not change `contracts/` or the SQL schema.
To build an issue with `needs-a-human`, answer its questions in a comment, then add `agent:implement`.

The workflows set `agent:in-progress`, `agent:queued` and `agent:blocked`. When a run fails, the issue or pull request gets `agent:blocked`. To try again, add the first label again.
A blocked ticket of `agent:implement-spec` is different: remove `agent:blocked` from the ticket, then start the workflow by hand with the number of the spec.
If `agent:implement-spec` cannot make the queue, the spec gets no label or comment: read the log in the Actions tab.

| File | Job |
|---|---|
| `.github/workflows/agent-*.yml` | The labels, branches, comments and pull requests |
| `.github/actions/agent-setup/action.yml` | Installs Python, the UI and Claude Code, and starts the test database |
| `.github/agents/*.md` | The prompts |
| `scripts/run_agent.py` | Starts Claude, and checks the JSON that it returns. It also sets the model. |

The reviewer runs the mutation tests only on its own fixes, because the implementer already ran them on the rest.
The workflows upload only the screenshots that the text names.

The agents use the `pr` and `code-review` skills. Git ignores `.agents/` and `.claude/`, but these two skills are in git because the runner needs them. To add a different skill, use `git add -f`.

The repository needs two secrets: `CLAUDE_CODE_OAUTH_TOKEN` and `FACTORY_PAT`. The comment at the top of each workflow gives their permissions.

GitHub starts the issue workflows from `main` only. Thus a change to `agent-explore`, `agent-implement` or `agent-implement-spec` has an effect only after the merge. A change to `agent-review` has an effect on its own pull request.
