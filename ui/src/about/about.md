# About

The Business Survival Agent answers one question: "If I open this kind of business here, will it survive?" It covers walk-in businesses in Chicago. A LightGBM model gives the **Survival Probability**. The agent explains it with checked evidence from the neighbourhood, the busyness of the area and similar past openings.

## What is predicted

- **Business:** one licence account at one site. Its **Opening** is its first licence issue.
- **Survival:** the first licence term (24 months) is renewed into an unbroken next term. The renewal term starts within about 30 days of the first expiry. Late payment is ignored: Chicago has no grace period, only a 25% late fee.
- **Closure:** no renewal, a revoked licence, or a **Lapse** (renewed only after more than a year).
- **Not counted:** relocations, pop-ups, special events, peddlers, home-based and mobile businesses.
- **Cohorts:** the main results use 2020–2023 openings. COVID extensions distorted the expiry dates of 2018–19 openings, so v1 does not use them.
- **Label check:** 100 openings were checked by hand. The label noise is about 1.7% for 2020–23.

## Leakage controls

- **As-of Date everywhere:** every feature, tool and lookalike query sees only facts recorded before the As-of Date. That date is the opening date, or the latest data date for a future opening. The answer shows the date used.
- **Recorded, not backdated:** a fact counts from the date the city recorded it, never from the licence term dates. Renewals are often backdated.
- **Past outcomes wait:** a past opening counts as evidence only 12 months after its first licence ends.
- **Other sources by publication date:** census data counts from its real release date, busyness from the end of its period plus a delay.
- **One gate:** training and the live tools use the same as-of functions. Tools never read raw tables.
- **The model never sees names:** only the category, opening month and features. Neither the coordinates nor the map cell are model features.
- **The agent never sees names:** it gets IDs and structured fields only. The UI shows names for display.
- **Pre-registered Forecast:** the production model is frozen and its hashes are published. Each month it scores the new openings, and the scores go to the public repo before their outcomes are known.

## Disclosed limitations

- **Later corrections leak forward:** the as-of view is rebuilt from today's portal data. Later city corrections to addresses, coordinates, activities and statuses are already in it.
- **Training outcomes overlap the test period:** outcomes for the 2020–21 training openings resolve during 2022–24, which overlaps the 2023 test period. Both models in the Neighbour Lift comparison share this, so the comparison stays fair.

## Data sources

All sources are free.

| Source | Use |
|---|---|
| Chicago Business Licenses (`r5kz-chrr`) | Labels, openings and neighbours |
| Chicago rideshare (TNP) trips | Busyness: drop-offs and pick-ups per tract |
| CTA 'L' station entries, daily (`5neh-572f`) | Busyness |
| Divvy bike trips | Busyness: arrivals at stations near a site |
| US Census ACS 5-year estimates (tract) | Area controls: income and population |
| US Census Geocoder | Address to location and tract |

## Background: the 2020 study

In 2020 I showed that a new venue's neighbours predict its footfall. The SmartGrid algorithm used Foursquare check-ins in Patras and Oulu (Papadimitriou, Komninos & Garofalakis, [JAISE 2020](https://journals.sagepub.com/doi/full/10.3233/AIS-200561); [accepted manuscript](https://komninos.info/sites/default/files/ais-prepress_ais--1--1-ais200561_ais--1-ais200561.pdf); earlier [IE 2019 paper](https://ieeexplore.ieee.org/document/9117735)).

Its 86% means: for 86% of the new venues it could run on, the venue's 60-day average check-ins fell within the 95% interval of its neighbour cluster.

This project asks the same kind of question at city scale, with a hard outcome: licence **Survival**.
