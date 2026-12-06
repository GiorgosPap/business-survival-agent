"""PROTOTYPE: apply PLAN.md §3.3 label rules to 2018–2023 walk-in Openings and bucket outcomes.

python label_PROTOTYPE.py <lic.parquet> <categories.yaml> <outdir>
"""
import sys
from pathlib import Path

import pandas as pd
import yaml

lic_path, cat_path, out = sys.argv[1], sys.argv[2], Path(sys.argv[3])
out.mkdir(parents=True, exist_ok=True)
PULL = pd.Timestamp("2026-12-06")
TOL = 30
df = pd.read_parquet(lic_path)
df["biz"] = df.account_number + "-" + df.site_number
cfg = yaml.safe_load(Path(cat_path).read_text())

iss = df[df.application_type == "ISSUE"].copy()
iss["opening"] = iss.groupby("biz").license_start_date.transform("min")
first = iss[(iss.license_start_date == iss.opening) & iss.opening.between("2018-01-01", "2023-12-31")]
first = first[first.city.str.upper().str.strip() == "CHICAGO"]

act_to_cat = {a: c for c, v in cfg["categories"].items() for a in v.get("activities", [])}
lic_to_cat = {l: c for c, v in cfg["categories"].items() for l in v.get("licence_types", [])}
rank = {c: i for i, c in enumerate(cfg["precedence"])}
hx, weak = cfg["hard_exclude"], set(cfg.get("weak_activities", []))


def classify(g):
    acts = set(g.business_activity.dropna().str.split(r"\s*\|\s*").explode())
    lts = set(g.license_description)
    if lts & set(hx["licence_types"]) or any(p.lower() in a.lower() for a in acts for p in hx["activity_patterns"]):
        return None
    cats = {act_to_cat[a] for a in acts if a in act_to_cat and a not in weak} | {lic_to_cat[l] for l in lts if l in lic_to_cat}
    cats = cats or {act_to_cat[a] for a in acts & weak}
    return min(cats, key=rank.get) if cats else None


cat = first.groupby("biz").apply(classify).dropna().rename("category")
first = first[first.biz.isin(cat.index)]
later = df[df.biz.isin(cat.index)]
cloc = df[df.application_type == "C_LOC"]


def licence_outcome(row):
    """Outcome of one opening licence (one license_code) under §3.3."""
    E = row.expiration_date
    same = later[(later.biz == row.biz) & (later.license_code == row.license_code) & (later.license_id != row.license_id)]
    ren = same[(same.application_type == "RENEW") & (same.license_start_date > row.license_start_date)].sort_values("license_start_date")
    reiss = same[(same.application_type == "ISSUE") & (same.license_start_date > row.license_start_date)]
    moved = cloc[(cloc.account_number == row.account_number) & (cloc.license_code == row.license_code)
                 & (cloc.site_number != row.site_number) & (cloc.license_start_date > row.license_start_date)
                 & (cloc.license_start_date <= E + pd.Timedelta(days=TOL))]
    r = {"E": E, "term_days": (E - row.license_start_date).days, "status": row.license_status,
         "status_change": row.license_status_change_date, "n_renew": len(ren), "reissue": len(reiss) > 0,
         "relocated": len(moved) > 0}
    if len(ren):
        f = ren.iloc[0]
        r["gap_days"] = (f.license_start_date - E).days
        r["paid_late_days"] = (f.date_issued - E).days
    if r["relocated"]:
        b = "relocation"
    elif row.license_status == "REV":
        b = "revoked"
    elif not len(ren):
        b = "never_renewed" if E + pd.Timedelta(days=TOL) < PULL else "censored"
    elif r["gap_days"] < -TOL:
        b = "renewed_before_stored_expiry"
    elif r["gap_days"] <= TOL:
        b = "late" if r["paid_late_days"] > TOL else "unbroken"
    elif r["gap_days"] <= 365:
        b = "gap_under_1y"
    else:
        b = "lapse"
    r["bucket"] = b
    return pd.Series(r)


per = pd.concat([first[["biz", "license_id", "license_code", "license_description"]].reset_index(drop=True),
                 first.reset_index(drop=True).apply(licence_outcome, axis=1)], axis=1)
per.to_parquet(out / "per_licence.parquet")

LABEL = {"unbroken": "Survival", "late": "Survival", "renewed_before_stored_expiry": "Closure?",
         "gap_under_1y": "unspecified", "lapse": "Closure (Lapse)", "never_renewed": "Closure",
         "revoked": "Closure", "relocation": "Excluded", "censored": "censored"}
ORDER = ["relocation", "unbroken", "late", "renewed_before_stored_expiry", "gap_under_1y", "lapse", "revoked", "never_renewed", "censored"]


def biz_outcome(g):
    bs = set(g.bucket)
    b = min(bs, key=ORDER.index)
    return pd.Series({"bucket": b, "rule_label": LABEL[b], "n_opening_licences": len(g),
                      "mixed_licences": len({LABEL[x] for x in bs}) > 1, "buckets": "|".join(sorted(bs)),
                      "term_days": g.term_days.max()})


bz = per.groupby("biz").apply(biz_outcome).join(cat)
bz = bz.join(first.groupby("biz").agg(opening=("license_start_date", "first"), account=("account_number", "first"),
                                      dba=("doing_business_as_name", "first"), address=("address", "first")))
bz["year"] = bz.opening.dt.year
bz.to_parquet(out / "businesses.parquet")
print(pd.crosstab(bz.bucket, bz.year, margins=True).to_string())
print("\nmixed-licence businesses:", bz.mixed_licences.sum(), " multi-licence:", (bz.n_opening_licences > 1).sum())
print("\nfirst-term length (days) by opening year:")
print(bz.groupby("year").term_days.describe(percentiles=[.1, .5, .9]).round(0).to_string())
print("\nshare of first terms > 800 days:", bz.groupby("year").term_days.apply(lambda s: (s > 800).mean()).round(2).to_dict())
