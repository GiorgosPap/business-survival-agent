# Tools pass locations as H3 IDs, and the harness injects a QueryContext

Every MCP tool takes and returns locations as an H3 cell ID: resolution 15 (~1 m) for an exact point, resolution 9 for an area-scan cell scored at its centre. The harness rejects any location ID that neither the user's question nor an earlier tool gave in this Run or an earlier Run of the same Conversation (#34, #41), so a mis-copied or invented place is never scored. An ID in the question counts because the eval questions name a cell instead of an address (#31). The **As-of Date**, the Business IDs to exclude (backtest mode) and the run ID travel in a `QueryContext` that the harness injects into every call. The LLM never sees it, and servers reject calls without it, with no default to today.

H3 is only a handle. It is never a model feature (see the spatial-unit decision in PLAN.md §3.4).

## Considered Options

- **lat/lng floats carried by the LLM:** rejected. Small local models mis-copy digits, round, swap, or pair the lat of one site with the lng of another, and a wrong point is silently scored hundreds of metres away.
- **Address strings to every tool:** rejected. Every tool would geocode again: slower, and the point can differ between calls.
- **Harness-issued references (`loc_1`) mapped to lat/lng:** considered. Server contracts stay readable, but it adds a per-run mapping table to the harness. H3 IDs give the same copy safety and are stateless, since every server decodes them with `h3`/`h3-js`, and area cells use the same type.
- **`as_of` as an LLM-visible argument:** rejected. It lets the model, or a prompt injection, move the date and leak the future (ADR 0001).

## Consequences

- Traces show H3 IDs, not coordinates: Langfuse spans should also log the decoded lat/lng.
- A follow-up on a highlighted area cell passes its res-9 ID straight to `score_openings`.
- Every server depends on the shared `contracts/` schemas and checks `contract_version` at start-up.
