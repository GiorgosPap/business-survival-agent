# Business Survival Agent

Predicts whether a walk-in business opening at a given Chicago location would survive its first licence term, judging mainly by the businesses around it, and explains the prediction with checked evidence.

## Language

### Businesses and outcomes

**Business**:
One account trading at one site, identified by the licence account and site number. A business holding several licences at the same site is still one **Business**.
_Avoid_: Store, shop, venue, unit, licence

**Opening**:
The first licence ever issued to a **Business**; its opening date is the day that licence's term starts, not the day it was issued. A **Business** whose first licence came with a **Relocation**, or is older than the licence records, has no **Opening**.
_Avoid_: Launch, start, new venue

**Planned Opening**:
A hypothetical **Opening** that a user asks about: a **Walk-in Category**, a location and an opening date.
_Avoid_: Prospective Opening, reference point, query, candidate site, site (a site is only the location: two **Planned Openings** can share one)

**Survival**:
The first licence term of an **Opening** was renewed into an unbroken next term. Lateness in paying the renewal does not matter; only the continuity of the term does.
_Avoid_: Success, renewal rate, staying open

**Closure**:
An **Opening** without **Survival**: its first licence was never renewed, was revoked, or was taken up again only after a break. A break of more than a year is also a **Lapse**.
_Avoid_: Failure, death, shutdown

**Exit**:
A **Business** of any age whose licence ran out or was revoked and was not renewed by the **As-of Date**. A return within a year undoes the **Exit**; a return after more than a year makes it a **Lapse** instead. A **Closure** is stricter: any break after the first term counts.
_Avoid_: Closure (only the first term), churn (only allowed in the model feature names `churn_*`, which follow the Features & baselines spec, #33), shutdown

**Lapse**:
A **Business** whose licence ended and was renewed only after a gap of more than a year. Counted as a **Closure** and flagged; counted on its own, never as an **Exit**.
_Avoid_: Late renewal, reopening

**Relocation**:
A **Business** that formally moves to a new address. Excluded from **Survival**, **Closure** and **Exit**, and no longer counted at its old address.
_Avoid_: Move, change of location

### Categories

**Walk-in Category**:
A group of business activities whose customers come to the premises, so the surroundings plausibly matter. Only these are predicted, and the app answers for all of them.
_Avoid_: Business type, sector, vertical, supported category

### Places and neighbours

**Neighbour**:
Any **Business** with a valid licence near a location on a given date.
_Avoid_: Competitor (a competitor is a **Neighbour** in the same **Walk-in Category**; "competition" is only allowed in the model feature names `competition_*`, which follow the Features & baselines spec, #33), nearby venue

**Neighbourhood**:
The **Neighbours** within fixed rings of 150, 400 and 800 metres around a location.
_Avoid_: Area, zone, cluster, community area (an official city area, a different thing)

**Busyness**:
How many people arrive at or pass through the area around a location, estimated from rideshare drop-offs, train-station entries and bike-share arrivals. It describes the area, never a single **Business**'s visitors.
_Avoid_: Footfall Proxy (former name), footfall, visits, traffic, foot traffic

**Tract**:
A US census tract: a small official area of a few city blocks, drawn by the Census Bureau to hold about 4,000 residents and redrawn each decennial census. Rideshare trips are published only at this grain, so a location's rideshare **Busyness** is that of the tract it stands in.
_Avoid_: Block, block group, zone, community area (a larger official city area)

**Lookalike**:
A past **Opening** similar to a **Planned Opening**, whose outcome was already known on its **As-of Date**.
_Avoid_: Precedent, similar case, example, analogue, comparable

**Lookalike Vote**:
The share of a **Planned Opening**'s **Lookalikes** that reached **Survival**, for example 3 of 5. Context for the **Survival Probability**, never a second estimate of it.
_Avoid_: Lookalike probability, precedent score, lookalike survival rate

**As-of Date**:
The day a question is judged from: only what had been recorded before that day counts. It is the opening date, or the latest data date when the opening is still in the future.
_Avoid_: Cutoff, snapshot date, today

### Prediction and proof

**Survival Probability**:
The chance of **Survival** that the model gives a **Planned Opening**, together with its interval. The agent reports it and never changes it.
_Avoid_: Score, success rate, confidence (see **Low Confidence**)

**Category Average**:
The share of a **Walk-in Category**'s **Openings** in the calibration year that reached **Survival**, with its range. The yardstick a **Survival Probability** is compared against.
_Avoid_: Base rate, baseline, typical survival

**Low Confidence**:
The flag on an answer whose **Survival Probability** says little beyond the **Category Average**: it sits close to it, the category's model is weak, or few past **Openings** scored like it. The answer names which reason applies.
_Avoid_: Uncertain, unreliable, low score

**Neighbour Lift**:
How much better **Survival** is predicted with **Neighbourhood** information than without it, on top of the category and the **Busyness**. The headline result.
_Avoid_: Neighbour effect, uplift

**Pre-registered Forecast**:
Predictions for real future **Openings**, frozen and published before their outcomes exist, then scored when they do.
_Avoid_: Live forecast, future test

**Run**:
One question answered from start to end: the tool calls, the answer, and its trace. Budgets, number checks and evals count per Run.
_Avoid_: Turn, session, request

**Conversation**:
A chain of **Runs** where each later Run sees the earlier answers, but not their raw tool results.
_Avoid_: Thread, chat, session

**Explanation**:
The only part of an answer the LLM writes: a headline, claims and follow-ups. Each claim cites the tool results it rests on. The harness copies the figures the UI shows big from tool results, not from the **Explanation**.
_Avoid_: Narrative, LLM output, response

**Tool Call Record**:
One row per tool call in a **Run**: the `tr_NN` ID, server, tool, arguments, success or error code, time taken and whether it was retried.
_Avoid_: Ledger, ledger entry, tool log

**QueryContext**:
What the harness attaches to every MCP tool call in a **Run**: the **As-of Date**, the Businesses to exclude in backtest mode, and the run ID. MCP servers read it; the LLM never sees it, so it cannot move the date or unhide a Business.
_Avoid_: Agent context, tool arguments

**Business Survival Agent**:
The single assistant that answers user questions about **Planned Openings**, using the model's **Survival Probability**, **Neighbours**, **Busyness** and **Lookalikes** as evidence.
_Avoid_: Site analyst, business predictor, surveyor
