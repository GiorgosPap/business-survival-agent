# TASK: 100-Opening label hand-check (throwaway)

For the wayfinder ticket [Do the label rules hold on a 100-business hand check?](https://github.com/GiorgosPap/business-survival-agent/issues/3). Lives only on `task/label-hand-check`; never merged.

## Check (human)

1. Open `checking.html` in a browser (works offline; progress saves in localStorage).
2. For each case, read the licence rows and pick Survival / Closure / Lapse / Exclude / Unsure **before** the rule's label is revealed.
3. Click **Download results CSV** and attach `handcheck_results.csv` to the ticket.

## Rebuild

```sh
# full r5kz-chrr pull (1.21M rows, 2026-12-06) -> lic.parquet, then:
python label_PROTOTYPE.py lic.parquet categories.PROTOTYPE.yaml out/
python make_sheet_PROTOTYPE.py lic.parquet out/   # needs checking_template.html next to it
```

## Rules as coded (PLAN.md §3.3)

- **Opening licences**: every ISSUE of the Business starting on its first ISSUE date; walk-in per the v0.2 category YAML; Chicago; 2018–2023.
- **Per licence**, first RENEW of the same licence code at the same site, gap = its term start − first stored expiry:
  - `relocation`: a `C_LOC` of the same account + licence code to a new site before expiry + 30 d (checked first)
  - `revoked`: opening licence status `REV`
  - `never_renewed`: no RENEW
  - `renewed_before_stored_expiry`: gap < −30 d (COVID-extended expiries)
  - `unbroken` / `late`: |gap| ≤ 30 d; `late` when the renewal was recorded > 30 d after expiry
  - `gap_under_1y`: 30 d < gap ≤ 365 d (the rules don't say); `lapse`: gap > 365 d
- **Business** takes the best licence outcome; `mixed_licences` flags disagreement between its licences.

## Sample (seed 3)

| Stratum | n |
|---|---:|
| Unbroken renewal | 20 |
| Never renewed | 18 |
| Late renewal | 15 |
| Renewed before stored expiry | 12 |
| Lapse | 10 |
| Relocation | 7 |
| Multi-licence, mixed outcomes | 7 |
| Revoked | 6 |
| Short first term (< 300 days) | 5 |

Round-robin over opening years within each stratum: 22 / 20 / 19 / 14 / 13 / 12 for 2018–2023. `sample_key.csv` holds the rule labels: don't open it before checking.
