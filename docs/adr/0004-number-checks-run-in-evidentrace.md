# Number checks run in Evidentrace, after the run, and never change the answer

The number checker that traces every figure in a claim to its cited tool results is not built into the harness. It runs in Evidentrace (the owner's own agent-evaluation platform): the harness attaches an `output_contract` and `verification_rules` to each trace, and custom `match` comparators, registered with the Evidentrace SDK, hold the figure-matching rules. The agent only ships the trace. A failed check is evidence about how well the agent performs, reported per run and per eval set. It never triggers a repair, a dropped claim or a failed run. Langfuse stays for tracing and debugging.

## Considered Options

- **In-harness hard gate with repair (the original PLAN.md design):** rejected. It means a second, bespoke checker inside the agent and a repair loop that hides how often the model gets numbers wrong. Checking after the run keeps the agent simple and keeps the failure rate visible.
- **Replace Langfuse with Evidentrace:** rejected for v1. Langfuse is already wired for tracing, and Evidentrace's job here is judging the run, not debugging it.

## Consequences

- A wrong figure can reach the user in live mode. Numbers the UI shows big (p, interval, average, drivers) are still copied by the harness from tool results (answer-schema decision); only figures inside the LLM's narrative text are at risk.
- Custom comparators run only on a local or self-hosted Evidentrace engine (or in-process with `evaluate_local`), not over cloud ingest.
- The Evidentrace SDK and engine are private until the owner opens them (planned for early 2027). Until then the repo can't be run end to end by others with checks on, so the Evidentrace export must be switchable off (`EVIDENTRACE_ENABLED=false`).
