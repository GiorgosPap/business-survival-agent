# Footfall Proxy sources: what is usable, at what grain (2020–2025 Openings)

Research for issue #5 (map #2). Checked 2026-12-03 against the City of Chicago data portal (dataset metadata via `/api/views/<id>.json` and live SoQL queries), Divvy's system-data page and its public S3 bucket (files downloaded and profiled), Socrata developer docs, and Census Bureau pages. Terms in **bold** follow GLOSSARY.md.

## TL;DR

| Source | Covers 2020–2025? | Spatial grain | Time grain | Main gaps |
|---|---|---|---|---|
| Rideshare (TNP) `m6dm-c72p` → `n26f-ihde` → `6dvr-xwnh` | Yes, no gaps between datasets (Nov 2018 → Oct 2026 at time of check) | Census tract, or only community area when masked | Trip start/end rounded to 15 min | About a third of tract values blanked for privacy (falls back to community area; ~48% blank on a 2020 sample day); **2010 tract GEOIDs in all three datasets, including 2023–2025** (§5) |
| CTA 'L' entries `5neh-572f` | Yes (2001 → 2026-09-30) | 'L' station (144 in 2020; +Damen-Lake from 2024-07) | Day (with W/A/U day type) | Points only at stations; a station is located via `8pix-ypme` `map_id` |
| Divvy portal `fg6s-gzvg` | **No: ends 2019-12-31** | Station | Second | Use the S3 files from 2020 on |
| Divvy S3 files 2020– | Yes (2020 Q1 file, then monthly from 2020-04) | Station coordinates for station trips; **2-decimal (~1.1 × 0.8 km) rounded lat/lng for e-bike trips that end off-station** | Second (ms from late 2025) | ~27–29% of e-bike arrivals have no station; e-bikes start 2020-07-13 |

Bottom line for the **Footfall Proxy**: rideshare drop-offs per tract and CTA daily entries are both usable for the whole 2020–2025 window. Divvy is usable only as **station arrivals** (station-located rows); off-station e-bike arrivals are too coarse (≈1 km grid) for the 150/400/800 m **Neighbourhood** rings and should be dropped or aggregated to a coarse cell. PLAN.md §3.1 needs two corrections: the Divvy portal dataset ends with 2019, not 2020 (2020 Q1 is already in Divvy's S3 files); and rideshare tracts are 2010-vintage throughout, while ACS 5-year from 2016–2020 onwards uses 2020 tracts, so the two must be bridged with the Census relationship file or put on a common grain (H3).

## 1. Rideshare (TNP) trips

### Dataset boundaries

| Dataset | Name | Metadata "Time Period" | Checked range of `trip_start_timestamp` | Rows |
|---|---|---|---|---|
| `m6dm-c72p` | Transportation Network Providers - Trips (2018 - 2022) | November 2018 to December 2022 | 2018-11-01T00:00 → 2022-12-31T23:45 | 299,602,996 |
| `n26f-ihde` | Transportation Network Providers - Trips (2023-2024) | 2023-2024 | … → 2024-12-31T23:45 | (count query timed out) |
| `6dvr-xwnh` | Transportation Network Providers - Trips (2025-) | January 2025 to present; "Data are updated monthly" | 2025-01-01T00:00 → 2026-10-31T23:45 | (count query timed out) |

Sources: `https://data.cityofchicago.org/api/views/{m6dm-c72p,n26f-ihde,6dvr-xwnh}.json` (description and `metadata.custom_fields`); SoQL `min/max(trip_start_timestamp)` and `ORDER BY … LIMIT 1` queries on `/resource/<id>.json`.

- The three datasets abut exactly at calendar-year boundaries; there is no overlap and no gap. Split on `trip_start_timestamp`.
- Schema: `n26f-ihde` adds three columns, marked "NEW IN THIS DATASET": `percent_time_chicago`, `percent_distance_chicago`, `shared_trip_match`. `6dvr-xwnh` keeps them. All other columns (tracts, community areas, centroids, fares) are the same across the three. Source: column descriptions in the view metadata.
- Each trip has `pickup_census_tract` / `dropoff_census_tract` (text, 11-digit GEOID), `pickup_community_area` / `dropoff_community_area` (number), and centroid lat/lng of the tract, "or the community area if the census tract has been hidden for privacy". Tracts and community areas "will be blank for locations outside Chicago". Source: column descriptions.
- `6dvr-xwnh` was last updated 2026-11-24 and is current through October 2026, so it lags about one month.

### Masking rules

From the dataset descriptions: "Census Tracts are suppressed in some cases, and times are rounded to the nearest 15 minutes. Fares are rounded to the nearest $2.50 and tips are rounded to the nearest $1.00."

From the City's privacy article "How Chicago Protects Privacy in TNP and Taxi Open Data" (https://data.cityofchicago.org/stories/s/82d7-i4i2, originally 2019-04-12, linked from all three datasets):

- Time: every trip is rounded to the nearest 15-minute interval.
- Space: no lat/lng, only the census tract of start and end.
- **Suppression rule:** "If the above method resulted in any aggregation having two or fewer unique trips in the same census tract and 15-minute time window, the geographical space published was widened to the Community Area level for both ends of that trip."
- "As a result of this protection, approximately a third of census tracts that would otherwise be shown in the initial dataset are blank. (Others are blank because of missing data or falling outside Chicago.)"
- The method has been in use since 2016.

Implications for the **Footfall Proxy**:

- Masking is **not random**: it removes trips in low-traffic tract × 15-minute cells, so quiet tracts and quiet hours lose the largest share. Counting only tract-coded drop-offs biases quiet tracts downwards. PLAN.md's rule ("masked tracts are missing, not zero") is right at the trip level, but a tract-level count also needs a fallback, e.g. allocate the community-area-only trips back to the community area's tracts, or use the community area as the grain for low-volume tracts.
- A masked trip is masked at **both** ends, so its drop-off is also only known at community-area level.
- A masked trip is identifiable as: tract blank **and** community area present. Tract blank **and** community area blank means outside Chicago or missing.

Measured on single sample days (§5): 33–35% of drop-offs had a blank tract in 2022, 2023 and 2025, and 48% on a 2020 day, when low COVID volumes pushed more tract × 15-minute cells under the threshold. These figures include outside-Chicago blanks. The split into masked vs outside-Chicago, per year and per tract, still needs the bulk export (§4).

## 2. CTA 'L' station entries, daily (`5neh-572f`)

- "Daily totals of ridership, by station entry, for each 'L' station dating back to 2001 … entries at all turnstiles, combined, for each station." Columns: `station_id`, `stationname`, `date`, `daytype` (W = weekday, A = Saturday, U = Sunday/holiday), `rides`. Source: view metadata.
- Range checked: 2001-01-01 → 2026-09-30 (1,342,175 rows, 148 distinct station IDs over all years). Last updated 2026-11-20, so it lags about two months.
- **Completeness 2020 → 2026-09-30:** every one of the 2,465 days has 143 or 144 station rows. One station joins mid-window: `41710` Damen-Lake, from 2024-07-01. (SoQL group-by on `date >= 2020-01-01`.)
- Counting rule (CTA readme `ridershipreadme.txt` attached to the dataset, 2011): an entry is counted "each time he or she passes through a turnstile"; cross-platform transfers are not counted. New Year's, Memorial Day, Independence Day, Labor Day, Thanksgiving and Christmas are coded as "Sundays" (U).
- Location: the dataset has no coordinates. Join `station_id` to `map_id` in "CTA - System Information - List of 'L' Stops" (`8pix-ypme`, 144 distinct `map_id`, with a `location` point).
- Grain for the **Footfall Proxy**: station-day counts at ~144 points. It measures people entering the system there, not arrivals; use it as "station entries within 400/800 m", with zero for sites without a station in range (that is a true zero, not missing).

## 3. Divvy

### Where the data is

- Portal dataset `fg6s-gzvg` "Divvy Trips": metadata Time Period "2013 to 2019"; checked range 2013-06-27 → **2019-12-31**, 21,242,740 rows; last updated 2020-05-19. **It contains no 2020 trips**, so PLAN.md §3.1 ("portal `fg6s-gzvg` to 2020") should read "to 2019". It is irrelevant for 2020–2025 **Openings** except as pre-2020 history.
- Divvy's system-data page (https://divvybikes.com/system-data) says data is "released on a monthly schedule" under the Divvy Data License Agreement, with staff trips and trips under 60 s removed. It lists the fields as start/end time, start/end station and rider type.
- The bucket `https://divvy-tripdata.s3.amazonaws.com/` (listed 2026-12-03) holds quarterly/annual files to `Divvy_Trips_2020_Q1.zip`, then one file per month from `202004-divvy-tripdata.zip` to `202610-divvy-tripdata.zip`. No months are missing in 2020-04 → 2026-10.
- Quirk: `202601-divvy-tripdata.zip` contains a CSV named `202501-divvy-tripdata.csv` whose rows are January 2026 (2025-12-31 → 2026-01-31). Read the dates, not the file names.

### Format after 2020

All files from `Divvy_Trips_2020_Q1` on share one 13-column schema (checked on 2020 Q1, 2020-04, 2020-12, 2023-01, 2026-01):

`ride_id, rideable_type, started_at, ended_at, start_station_name, start_station_id, end_station_name, end_station_id, start_lat, start_lng, end_lat, end_lng, member_casual`

- The 2020 Q1 file already uses this new format (the old format with `gender`, `birth_year`, `bike_id`, `from_station_id`… ends with 2019).
- `member_casual` replaces the old subscriber/customer field; no demographics after 2019.
- Timestamps gain milliseconds by 2026-01 (`2026-01-31 23:56:54.069`).
- From mid-2023 some files quote string fields (`"classic_bike"`); use a real CSV parser.

### `rideable_type` timeline (row counts from the files)

| Month | docked_bike | electric_bike | classic_bike |
|---|---|---|---|
| 2020-06 | 343,005 | – | – |
| 2020-07 | 549,545 | 1,935 (first 2020-07-13 11:27) | – |
| 2020-11 | 151,582 | 108,134 | – |
| 2020-12 | 13,004 | 47,953 | 70,616 |
| 2023-08 | 15,957 | 358,775 | 396,961 |
| 2023-09 | – | 318,999 | 347,372 |
| 2025-07 | – | 498,181 | 265,251 |

- E-bikes start 2020-07-13. `classic_bike` appears in 2020-12 and `docked_bike` disappears after 2023-08; both are pedal bikes returned to a dock, so treat them as one class. E-bikes are the majority of trips by 2025.
- No `electric_scooter` value was seen in the months sampled.

### Station coordinates vs e-bike (dockless) coordinates

Profiled on 2020-12, 2023-01 and 2026-01:

| | `end_station_id` blank | `end_lat` decimals when station blank | Coordinates when station present |
|---|---|---|---|
| classic / docked | 0.1–3% | (few rows) 2 decimals | one coordinate per station (the station's) |
| electric | **27–29%** | **2 decimals (~87%), 1 decimal (~13%)** | 2020-12: GPS (median 36 distinct `end_lat` per station); 2023-01, 2026-01: one coordinate per station |
| 2020 Q1–2020-04 (all docked) | ≤0.1% | – | one coordinate per station |

- An e-bike trip that ends away from a station keeps only lat/lng rounded to 0.01° (some to 0.1°). At Chicago's latitude, 0.01° is about 1.11 km north–south and 0.83 km east–west. That is coarser than the 800 m **Neighbourhood** ring, so these arrivals cannot be placed within the rings.
- For station-ended trips, the coordinates equal the station's location (from 2023 on; in late 2020 e-bike rows carried raw GPS even at stations). Use `end_station_id` plus a station location table, not the per-trip coordinates.
- Recommendation: build Divvy arrivals from station-ended trips only (≈71% of e-bike trips and ~99% of classic trips), counted per station and then summed within the rings. Report the dropped share. Off-station e-bike arrivals can at most feed a ~1 km grid-level count.
- Station IDs changed format: numeric in 2020 Q1 (`326`, 602 end stations), `TA…`/`KA…` codes by 2020-12 (641), a mix of formats in 2023-01 (942, e.g. `202480.0`, `TA1308000002`, `599`, `RP-001`), and `CHI00741`-style codes by 2026-01 (1,135). Build the station table from the files themselves (station ID + name + modal lat/lng per period), not from one snapshot, and expect to match stations across ID changes by name or location.

## 4. Socrata API: app tokens and bulk pulls

From https://dev.socrata.com/docs/app-tokens.html:

- Without a token, throttling is by source IP from a shared pool; "IP addresses that make too many requests during a given period may be subject to throttling."
- With a token: "Currently we do not throttle API requests that are using an application token, unless those requests are determined to be abusive or malicious." Throttled requests get HTTP 429. No numeric limit is published.
- Send the token in the `X-App-Token` header (SODA 2.x/3.0). Obtain one from a Socrata profile.

From https://dev.socrata.com/docs/endpoints.html and https://dev.socrata.com/docs/queries/limit.html:

- SODA 3.0 (`/api/v3/views/<id>/query.json`, also `/export.csv`) **requires** a user login or an app token on every query, and prefers POST.
- `$limit` max is 50,000 on 2.0 endpoints and unlimited on 2.1/3.0; with `$group`, the limit applies after aggregation.

Practical findings from this check (anonymous, 2.1 `/resource` endpoint):

- Metadata and small aggregates are fast; `min/max/count` over all of `m6dm-c72p` returned in under 2 minutes.
- A `GROUP BY dropoff_census_tract` over one week of TNP trips did not return within 290 s; over one day it took several minutes (under 10).
- So the TNP **Footfall Proxy** should be built by bulk-exporting each dataset (or month slices) to parquet with an app token and aggregating locally (DuckDB), not by server-side group-bys. That matches the PLAN.md §13 mitigation (snapshot raw data to parquet with dates).

## 5. Census tract vintage

- Census Bureau: 2020 tracts replaced 2010 tracts; the Bureau publishes "2020 Census Tract to 2010 Census Tract Relationship Files" (https://www.census.gov/geographies/reference-files/time-series/geo/relationship-files.2020.html).
- ACS: from the 2020 ACS on, "tracts, and block groups all use 2020 Census boundaries" (https://www.census.gov/programs-surveys/acs/technical-documentation/table-and-geography-changes/2020/geography-changes.html). So ACS 5-year 2016–2020 and later are on 2020 tracts; 2015–2019 and earlier are on 2010 tracts.
- Chicago publishes both boundary sets: "Boundaries - Census Tracts - 2010" (`74p9-q2aq`, 801 tracts, `geoid10`) and "Boundaries - Census Tracts - 2020" (`7qjk-677h`, 789 tracts, `tract_full`). 777 GEOIDs exist in both; 24 are 2010-only and 12 are 2020-only. A shared GEOID does not guarantee an identical boundary; use the relationship file.

**Rideshare stays on 2010 tracts through 2025.** One-day `GROUP BY dropoff_census_tract` samples, matched against both boundary sets:

| Sample day (dataset) | Distinct tract IDs | In 2010 set | 2010-only IDs | 2020-only IDs | Other Cook County (outside Chicago) |
|---|---|---|---|---|---|
| 2020-10-02 (`m6dm-c72p`) | 769 | 735 | 15 | **0** | 34 |
| 2022-10-07 (`m6dm-c72p`) | 910 | 746 | 16 | **0** | 164 |
| 2023-10-06 (`n26f-ihde`) | 964 | 769 | 19 | **0** | 195 |
| 2025-10-03 (`6dvr-xwnh`) | 1,009 | 782 | 22 | **0** | 227 |

No 2020-only GEOID appears in any sample, while 2010-only GEOIDs do (e.g. `17031320100`, a Loop tract that 2020 split into `…320101`/`…320102`, still gets 6,023 drop-offs on 2025-10-03). The "other" IDs all start `17031` and are suburban Cook County tracts, which appear more often in the 2023+ datasets. So the tract vintage did **not** change between the three rideshare datasets; it is 2010 throughout. The mismatch is between rideshare (2010 tracts) and ACS 2020+ (2020 tracts).

Also from these samples: the share of drop-offs with a blank tract was 47.8% (2020-10-02), 34.0% (2022-10-07), 32.9% (2023-10-06) and 34.5% (2025-10-03). This mixes privacy masking with outside-Chicago and missing values, so it is an upper bound on the masked share; it is consistent with the City's "approximately a third", and higher in 2020 when trip volumes were low.

Implication: map rideshare counts to the project's grain (H3 cell or ring) through the **2010** tract polygons (`74p9-q2aq`) for all years, and ACS 2020+ area controls through the 2020 polygons (`7qjk-677h`). If anything is joined at tract level across the two, use the Census 2020↔2010 relationship file.

## 6. Open items

- Masked-tract share per year and per tract, separated from outside-Chicago blanks: measure after the bulk export (§4).
- Station table for Divvy across ID-format changes: build from the files.
- Whether to add community-area-level rideshare as a fallback feature for masked/low-volume tracts: a feature-design decision for the Features & baselines spec.
