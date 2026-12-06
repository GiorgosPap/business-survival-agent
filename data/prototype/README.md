# PROTOTYPE: Walk-in Category mapping (throwaway)

Answers the wayfinder ticket [How do licence activities map to the Walk-in Categories?](https://github.com/GiorgosPap/business-survival-agent/issues/4). Lives only on the `prototype/walk-in-categories` branch, never merged.

## Run

```sh
# fetch the ISSUE / C_LOC rows of r5kz-chrr into <dir>/issue_<offset>.csv
for off in 0 50000 100000 150000 200000 250000; do
  curl -s -G https://data.cityofchicago.org/resource/r5kz-chrr.csv \
    --data-urlencode '$select=account_number,site_number,license_id,license_code,license_description,business_activity_id,business_activity,application_type,license_start_date,date_issued,city,license_status,latitude,longitude' \
    --data-urlencode "\$where=application_type in('ISSUE','C_LOC')" \
    --data-urlencode '$order=license_id' --data-urlencode '$limit=50000' --data-urlencode "\$offset=$off" \
    -o <dir>/issue_$off.csv
done
python data/prototype/category_counts_PROTOTYPE.py <dir> 0
```

## Definitions used

- **Business** = `account_number` + `site_number`; **Opening** = its earliest ISSUE licence (`license_start_date`), Chicago only.
- Activities are read from every licence that starts on the opening date (window 0). A 90-day window moves fewer than 40 Openings, so it is not worth the as-of risk.
- Multi-activity accounts (2,386) take the first category in the YAML's precedence order.

## Openings per category (window 0, pulled 2026-12-06)

| Category | 2020–23 | 2023 (test) | ≥150 in 2023? |
|---|---:|---:|---|
| Restaurants & food to go | 3,062 | 858 | yes |
| Convenience & grocery | 1,727 | 455 | yes |
| Personal care | 1,380 | 332 | yes |
| General merchandise | 1,302 | 297 | yes |
| Clothing & jewellery | 1,154 | 262 | yes |
| Neighbourhood services | 666 | 189 | yes |
| Phones & electronics | 391 | 91 | no |
| Fitness | 305 | 71 | no |
| Cafés, bakeries, delis | 146 | 31 | no (136 if cafés outrank restaurants) |
| Furniture & home | 137 | 31 | no |
| Bars | 47 | 15 | no |
| **Walk-in total** | **10,317** | **2,632** | |
| Excluded: no fixed premises (pop-ups, peddlers, events, shared kitchens, food trucks, home-based) | 6,792 | 2,061 | |
| Excluded: other (offices, tobacco-only, vehicles, childcare, …) | 4,659 | 1,176 | |

Full year-by-year tables: `out_window0/counts.csv`, `out_window90/counts.csv`.
