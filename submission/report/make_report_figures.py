"""National descriptive figures and numbers for the report (Ch. 5.1).

Reads only committed files in data/processed/ and writes to
submission/report/figures/. Run from the repo root:
    python submission/report/make_report_figures.py
"""
from pathlib import Path
import json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "figures"
OUT.mkdir(exist_ok=True)

dhai = pd.read_csv(ROOT / "data/processed/national_dhai_results.csv")
meta = json.loads((ROOT / "data/processed/national_dhai_metadata.json").read_text())
thr = meta["threshold_value"]
eligible = dhai[~dhai["is_urban_unit"] & ~dhai["known_anomaly"]]
print("eligible rows:", len(eligible))
print("underserved share by year:\n", eligible.groupby("year")["underserved"].agg(["sum", "count", "mean"]))

# Label transitions on the test pair (2020-21 -> 2021-22) and train pair
piv = eligible.pivot(index="unit_id", columns="year", values="underserved")
for a, b in [("2019-20", "2020-21"), ("2020-21", "2021-22")]:
    sub = piv[[a, b]].dropna().astype(int)
    print(f"\n{a} -> {b}: n={len(sub)}, same={int((sub[a]==sub[b]).sum())}")
    print(pd.crosstab(sub[a], sub[b]))

feats = ["sub_centres_per_100k", "phcs_per_100k", "chcs_per_100k",
         "sub_divisional_hospital_per_100k", "district_hospital_per_100k"]
print("\nSpearman correlation of rates (eligible, all years):")
print(eligible[feats].corr(method="spearman").round(2))

# Fig 1: D-HAI distribution per year with the cut-off
fig, ax = plt.subplots(figsize=(6.4, 3.2))
for y, c in zip(["2019-20", "2020-21", "2021-22"], ["#4C78A8", "#F58518", "#54A24B"]):
    v = eligible.loc[eligible["year"] == y, "D_HAI_national"].clip(upper=0.2)
    ax.hist(v, bins=60, range=(0, 0.2), histtype="step", lw=1.4, color=c, label=y)
ax.axvline(thr, color="black", ls="--", lw=1)
ax.text(thr + 0.002, ax.get_ylim()[1] * 0.9, f"P25 cut-off = {thr:.4f}", fontsize=8)
ax.set_xlabel("D-HAI (values above 0.2 shown at 0.2)")
ax.set_ylabel("Units")
ax.legend(frameon=False, fontsize=8)
fig.tight_layout()
fig.savefig(OUT / "dhai_distribution.png", dpi=200)

# Fig 2: share of eligible units underserved by state, 2021-22 (states with >= 5 units)
y = eligible[eligible["year"] == "2021-22"]
st = y.groupby("state")["underserved"].agg(["mean", "count"])
st = st[st["count"] >= 5].sort_values("mean")
print("\nState shares 2021-22 (>=5 units):\n", st.round(3).tail(10))
fig, ax = plt.subplots(figsize=(6.4, 5.2))
ax.barh(st.index, st["mean"], color="#4C78A8")
ax.set_xlabel("Share of units underserved, 2021-22")
ax.tick_params(axis="y", labelsize=7)
fig.tight_layout()
fig.savefig(OUT / "underserved_share_by_state.png", dpi=200)
print("\nwrote", list(OUT.iterdir()))
