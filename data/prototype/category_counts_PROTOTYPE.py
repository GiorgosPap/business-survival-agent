"""PROTOTYPE: count Chicago Openings per Walk-in Category under categories.PROTOTYPE.yaml.

python data/prototype/category_counts_PROTOTYPE.py <dir with issue_*.csv> [window_days]

The CSVs are the ISSUE / C_LOC rows of r5kz-chrr (see README.md next to this file).
"""
import glob
import sys
from pathlib import Path

import pandas as pd
import yaml

HERE = Path(__file__).parent
cfg = yaml.safe_load((HERE / "categories.PROTOTYPE.yaml").read_text())
window = int(sys.argv[2]) if len(sys.argv) > 2 else cfg["opening_licence_window_days"]

raw = pd.concat(pd.read_csv(f, dtype=str) for f in glob.glob(f"{sys.argv[1]}/issue_*.csv")).drop_duplicates()
raw["start"] = pd.to_datetime(raw.license_start_date, errors="coerce")
iss = raw[raw.application_type == "ISSUE"].copy()
iss["biz"] = iss.account_number + "-" + iss.site_number
iss["opening"] = iss.groupby("biz").start.transform("min")
lic = iss[(iss.start - iss.opening).dt.days.between(0, window)]
lic = lic[(lic.opening >= "2020-01-01") & (lic.opening < "2024-01-01")]
lic = lic[lic.city.str.upper().str.strip() == "CHICAGO"]

act_to_cat = {a: c for c, v in cfg["categories"].items() for a in v.get("activities", [])}
lic_to_cat = {l: c for c, v in cfg["categories"].items() for l in v.get("licence_types", [])}
seen = set(lic.business_activity.dropna().str.split(r"\s*\|\s*").explode())
missing = sorted(a for a in act_to_cat if a not in seen)
rank = {c: i for i, c in enumerate(cfg["precedence"])}
hx = cfg["hard_exclude"]


def classify(g):
    acts = set(g.business_activity.dropna().str.split(r"\s*\|\s*").explode())
    lts = set(g.license_description)
    if lts & set(hx["licence_types"]) or any(p.lower() in a.lower() for a in acts for p in hx["activity_patterns"]):
        return pd.Series({"cat": "EXCLUDED_hard", "n_cats": 0, "acts": " | ".join(sorted(acts))})
    weak = set(cfg.get("weak_activities", []))
    cats = {act_to_cat[a] for a in acts if a in act_to_cat and a not in weak} | {lic_to_cat[l] for l in lts if l in lic_to_cat}
    cats = cats or {act_to_cat[a] for a in acts & weak}
    if not cats:
        return pd.Series({"cat": "EXCLUDED_other", "n_cats": 0, "acts": " | ".join(sorted(acts))})
    return pd.Series({"cat": min(cats, key=rank.get), "n_cats": len(cats), "acts": " | ".join(sorted(acts))})


biz = lic.groupby("biz").apply(classify)
biz["year"] = lic.groupby("biz").opening.first().dt.year
out = HERE / f"out_window{window}"
out.mkdir(exist_ok=True)
biz.to_csv(out / "businesses.csv")

tab = pd.crosstab(biz.cat, biz.year, margins=True, margins_name="2020-23")
tab = tab.reindex(cfg["precedence"] + ["EXCLUDED_hard", "EXCLUDED_other", "2020-23"]).fillna(0).astype(int)
tab.to_csv(out / "counts.csv")
print(f"window={window} days; YAML activities not seen in 2020-23: {missing}\n")
print(tab.to_string())
multi = biz[biz.n_cats > 1]
print(f"\nmulti-category businesses: {len(multi)}")
print(multi.groupby("cat").size().to_string())
top_other = biz[biz.cat == "EXCLUDED_other"].acts.value_counts().head(25)
print("\ntop excluded_other activity sets:\n" + top_other.to_string())
