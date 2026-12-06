# As-of Date is enforced by recording date, with a fixed 12-month wait for past outcomes

A query as of date *d* sees only facts **recorded** before *d* (`date_issued`, `license_status_change_date`), not facts whose licence *term* starts before *d*, because about 40% of unbroken renewals are recorded after the expiry they continue and their terms are backdated (some up to ~4½ years). Past outcomes (**Lookalikes**, the past-survival feature) become eligible only 12 months after the first licence ends, the same wait for survivors and closures, and are then read from records made before *d*; area features use the licence state visible on *d*.

## Considered Options

- **Outcome known when the renewal is recorded:** rejected. Survivors become visible fast and closures slowly, so the Lookalike pool at any date is tilted towards survival.
- **12-month wait, then the final label:** rejected. About 5% of survivors are recorded more than 12 months after expiry, so the final label would leak a later record.
- **24-month wait:** rejected. As of 2023 it leaves only the COVID-distorted 2018–19 cohort as Lookalikes.
- **Final outcomes for area churn features:** rejected. They are always more than a year stale.

## Consequences

- Shortly after their wait ends, about 5% of real survivors appear as "not renewed (as of this date)". This makes Lookalikes slightly pessimistic, never optimistic.
- Area churn features are noisy, because late renewers look expired for a while. How long a licence must be expired to count as a closure is a feature-design choice.
- Lookalikes for 2023 openings come mostly from openings before about early 2020.
