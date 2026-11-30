# Plot test metrics with 95% bootstrap CIs for the five models and the
# persistence baseline. Run after significance_tests.py.
# Output: results/model_comparison_ci.png

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
cis = pd.read_csv(ROOT / "results" / "significance_metric_cis.csv")

# One persistence row per metric: label for F1, D-HAI score for ranking metrics
cis = cis[cis["Model"] != "Persistence (label)"].copy()
cis["Model"] = cis["Model"].replace({"Persistence (D-HAI score)": "Persistence"})

order = ["Gradient Boosting", "Random Forest", "Logistic Regression",
         "MLP", "Decision Tree", "Persistence"]
metrics = [("F1", "F1"), ("ROC_AUC", "ROC-AUC"), ("PR_AUC", "PR-AUC")]

fig, axes = plt.subplots(1, 3, figsize=(12, 4), sharey=True)
for ax, (key, label) in zip(axes, metrics):
    d = cis[cis["Metric"] == key].set_index("Model").loc[order]
    y = range(len(order))
    colors = ["#e07b20" if m == "Persistence" else "#0d4f5c" for m in order]
    ax.errorbar(d["Point"], y,
                xerr=[d["Point"] - d["CI_low"], d["CI_high"] - d["Point"]],
                fmt="none", ecolor="#999999", capsize=3)
    ax.scatter(d["Point"], y, c=colors, zorder=3)
    base = d.loc["Persistence", "Point"]
    ax.axvline(base, color="#e07b20", lw=1, ls="--")
    ax.set_title(label)
    ax.set_yticks(list(y))
    ax.set_yticklabels(order)
    ax.invert_yaxis()
    ax.grid(axis="x", alpha=0.3)
axes[1].set_xlabel("Test-set value with 95% bootstrap CI (B = 5,000, 601 units)")
fig.suptitle("No model is significantly better than persistence "
             "(F1: last year's label; ROC/PR-AUC: last year's D-HAI)", fontsize=11)
fig.tight_layout()
out = ROOT / "results" / "model_comparison_ci.png"
fig.savefig(out, dpi=200, bbox_inches="tight")
print("Saved", out)
