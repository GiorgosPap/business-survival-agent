"""PROTOTYPE: draw the stratified 100-Opening sample and write the blind checking page.

python make_sheet_PROTOTYPE.py <lic.parquet> <outdir with businesses.parquet>
"""
import html
import json
import sys
from pathlib import Path

import pandas as pd

lic_path, out = sys.argv[1], Path(sys.argv[2])
bz = pd.read_parquet(out / "businesses.parquet")
per = pd.read_parquet(out / "per_licence.parquet")
df = pd.read_parquet(lic_path)
df["biz"] = df.account_number + "-" + df.site_number

QUOTA = [  # (stratum, n, mask)
    ("multi-licence, mixed outcomes", 7, bz.mixed_licences),
    ("short first term (<300 days)", 5, bz.term_days < 300),
    ("relocation", 7, bz.bucket == "relocation"),
    ("revoked", 6, bz.bucket == "revoked"),
    ("lapse", 10, bz.bucket == "lapse"),
    ("renewed before stored expiry", 12, bz.bucket == "renewed_before_stored_expiry"),
    ("late renewal", 15, bz.bucket == "late"),
    ("never renewed", 18, bz.bucket == "never_renewed"),
    ("unbroken renewal", 20, bz.bucket == "unbroken"),
]
taken, rows = set(), []
for name, n, mask in QUOTA:
    pool = bz[mask & ~bz.index.isin(taken)].sample(frac=1, random_state=3)
    pool = pool.assign(_r=pool.groupby("year").cumcount()).sort_values(["_r", "year"])  # round-robin over years
    pick = pool.head(n).drop(columns="_r").assign(stratum=name)
    taken |= set(pick.index)
    rows.append(pick)
sample = pd.concat(rows).sample(frac=1, random_state=7)
sample.insert(0, "case", [f"C{i:03d}" for i in range(1, len(sample) + 1)])
sample.to_csv(out / "sample_key.csv")
print(pd.crosstab(sample.stratum, sample.year, margins=True).to_string())

COLS = ["site_number", "license_description", "application_type", "license_start_date", "expiration_date",
        "date_issued", "license_status", "license_status_change_date", "address"]
fmt = lambda v: "" if pd.isna(v) else (v.strftime("%Y-%m-%d") if isinstance(v, pd.Timestamp) else html.escape(str(v)))
cards = []
for biz, s in sample.iterrows():
    acc = df[df.account_number == s.account]
    own = acc[acc.biz == biz]
    codes = set(own.license_code)
    other = acc[(acc.biz != biz) & acc.license_code.isin(codes)
                & acc.license_start_date.between(s.opening - pd.Timedelta(days=1100), s.opening + pd.Timedelta(days=1500))]
    n_other_sites = acc[acc.biz != biz].site_number.nunique()
    hist = pd.concat([own, other.head(25)]).sort_values(["license_start_date", "site_number"])
    trs = "".join(
        f'<tr class="{"own" if r.biz == biz else "other"} {r.application_type}">' + "".join(f"<td>{fmt(r[c])}</td>" for c in COLS) + "</tr>"
        for _, r in hist.iterrows())
    q = html.escape(f"{s.address}, Chicago IL")
    cards.append(f"""
<section class="card" id="{s.case}" data-case="{s.case}" data-rule="{html.escape(s.rule_label)}" data-bucket="{html.escape(s.bucket)}" data-stratum="{html.escape(s.stratum)}">
 <h2>{s.case} · {fmt(s.dba)} <small>{html.escape(s.category)} · opened {fmt(s.opening)} · account {s.account}, site {biz.split('-')[1]}</small></h2>
 <p class="meta">{fmt(s.address)} · <a href="https://www.google.com/maps/search/?api=1&query={q}" target="_blank">map</a> ·
  <a href="https://data.cityofchicago.org/resource/r5kz-chrr.json?account_number={s.account}" target="_blank">raw records</a> ·
  account has {n_other_sites} other site(s){' (only same-licence rows near the opening shown)' if len(other) else ''}</p>
 <table><thead><tr><th>site</th><th>licence</th><th>type</th><th>term start</th><th>expiry</th><th>recorded (issued)</th><th>status</th><th>status change</th><th>address</th></tr></thead><tbody>{trs}</tbody></table>
 <div class="verdict">
  {''.join(f'<label><input type="radio" name="v{s.case}" value="{v}">{v}</label>' for v in ["Survival", "Closure", "Lapse", "Exclude", "Unsure"])}
  <input class="note" placeholder="why / edge case (optional)">
  <span class="reveal"></span>
 </div>
</section>""")

page = (Path(__file__).parent / "checking_template.html").read_text()
page = page.replace("{{CARDS}}", "".join(cards)).replace("{{N}}", str(len(sample)))
(out / "checking.html").write_text(page)
print("wrote", out / "checking.html")
