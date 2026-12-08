# Number checks run in Evidentrace, after the run, and never change the answer

The number checker that traces every figure in a claim to its cited tool results is not built into the harness. It runs in Evidentrace (the owner's own agent-evaluation platform), against the trace the harness ships after each run; the figure-matching rules live in the repo. The agent only ships the trace. A failed check is evidence about how well the agent performs, reported per run and per eval set. It never triggers a repair, a dropped claim or a failed run. Langfuse stays for tracing and debugging.

## Considered Options

- **In-harness hard gate with repair (the original PLAN.md design):** rejected. It means a second, bespoke checker inside the agent and a repair loop that hides how often the model gets numbers wrong. Checking after the run keeps the agent simple and keeps the failure rate visible.
- **Replace Langfuse with Evidentrace:** rejected for v1. Langfuse is already wired for tracing, and Evidentrace's job here is judging the run, not debugging it.

## Consequences

- A wrong figure can reach the user in live mode. Numbers the UI shows big (p, interval, average, drivers) are still copied by the harness from tool results (answer-schema decision); only figures inside the LLM's **Explanation** text are at risk.
- Evidentrace is private until the owner opens them (planned for early 2027). Until then the harness holds only a placeholder for the export, and the export must be switchable off (`EVIDENTRACE_ENABLED=false`).
