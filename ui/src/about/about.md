# About

The Business Survival Agent answers one question: "If I open this kind of business here, will it survive?" It covers walk-in businesses in Chicago. A LightGBM model gives the **Survival Probability**. The agent explains it with checked evidence: the **Neighbourhood** of the site, its **Busyness** and **Lookalikes** (similar past **Openings**).

## What is predicted

- **Business:** one licence account at one site. Its **Opening** is its first licence issue.
- **Survival:** the first licence term (24 months) is renewed into an unbroken next term. The renewal term starts within about 30 days of the first expiry. Late payment does not change the label. Chicago has no grace period, only a 25% late fee.
- **Closure:** no renewal, a revoked licence, or a **Lapse** (renewed only after more than a year).
- **Not counted:** relocations, pop-ups, special events, peddlers, home-based and mobile businesses.
- **Cohorts:** the main results use 2020–2023 Openings. COVID extensions distorted the expiry dates of 2018–19 Openings, so v1 does not use them.
- **Label check:** the agent checked 100 Openings. The label noise is about 1.7% for 2020–23.

## Leakage controls

- **As-of Date everywhere:** every feature, tool and **Lookalike** query sees only facts recorded before the As-of Date. That date is the opening date, or the latest data date for a future opening. The answer shows the date used.
- **Recorded, not backdated:** a fact counts from the date the city recorded it, never from the licence term dates. The city often backdates renewals.
- **Area features:** density, competition, churn and **Neighbour** age use the licence state on the As-of Date, not final outcomes.
- **Past outcomes wait:** a past Opening counts as evidence only 12 months after its first licence ends.
- **Other sources by publication date:** census data counts from its real release date, busyness from the end of its period plus a delay.
- **The harness binds the As-of Date:** the harness sets the date one time for each question and adds it to every tool call. The LLM never sees or sets it.
- **One gate:** training and the live tools use the same as-of functions. Tools never read raw tables.
- **The model never sees names:** only the category, opening month and features. Neither the coordinates nor the map cell are model features.
- **The agent never sees names:** it gets IDs and structured fields only. The UI shows names for display.
- **Pre-registered Forecast:** at milestone M6, we will freeze the production model and publish its hashes. Each month, it will score the new Openings. The scores will go to the public repo before their outcomes are known.

## Disclosed limitations

- **Later corrections leak forward:** the as-of view is rebuilt from today's portal data. Later city corrections to addresses, coordinates, activities and statuses are already in it.
- **Training outcomes overlap the test period:** outcomes for the 2020–21 training Openings resolve during 2022–24, which overlaps the 2023 test period. Both models in the Neighbour Lift comparison share this, so the comparison stays fair.

## Data sources

All sources are free.

| Source | Use |
|---|---|
| Chicago Business Licenses (`r5kz-chrr`) | Labels, Openings and Neighbours |
| Chicago rideshare (TNP) trips (`m6dm-c72p`, `n26f-ihde`, `6dvr-xwnh`) | Busyness: rideshare drop-offs per tract |
| CTA 'L' station entries, daily (`5neh-572f`) | Busyness |
| Divvy bike trips (`fg6s-gzvg` to 2019, then Divvy's monthly files) | Busyness: arrivals at stations near a site |
| US Census ACS 5-year estimates (tract) | Area controls: income and population |
| US Census Geocoder | Address to location and tract |

## Background: the 2020 study

In 2020 I showed that a new venue's neighbours predict its footfall. The SmartGrid algorithm used Foursquare check-ins in Patras and Oulu (Papadimitriou, Komninos & Garofalakis, [JAISE 2020](https://journals.sagepub.com/doi/full/10.3233/AIS-200561); [accepted manuscript](https://komninos.info/sites/default/files/ais-prepress_ais--1--1-ais200561_ais--1-ais200561.pdf); earlier [IE 2019 paper](https://ieeexplore.ieee.org/document/9117735)).

Its 86% means: for 86% of the new venues it could run on, the venue's 60-day average check-ins fell within the 95% interval of its neighbour cluster.

This project asks the same kind of question at city scale, with a hard outcome: licence **Survival**.
