# National Healthcare Accessibility Project
# Statistical comparison of each tuned model against the persistence baseline
# on the chronological test transition (2020-21 -> 2021-22, 601 units).
#
# Run after train_advanced_models.py (reads its per-unit test probabilities).
#
# Two baselines:
#   persistence        last year's underserved label (0/1). This is the baseline
#                      reported elsewhere in the repo.
#   persistence_score  last year's D-HAI score, negated so that lower access =
#                      higher risk. Hard labels are identical to persistence
#                      (D-HAI <= P25 cut-off) but it can rank units, so it is
#                      the fair baseline for ROC-AUC / PR-AUC.
#
# Tests:
#   1. Exact McNemar test on hard labels (model vs persistence), Holm-corrected
#      across the five models.
#   2. Paired bootstrap (B = 5000, resampling units) of the difference
#      model - baseline in F1, ROC-AUC and PR-AUC, with 95% percentile CIs and a
#      two-sided bootstrap p-value.
#
# Outputs:
#   results/significance_mcnemar.csv
#   results/significance_bootstrap.csv
#   results/significance_metric_cis.csv   (95% CI of each metric on its own)

from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import binomtest
from sklearn.metrics import f1_score, roc_auc_score, average_precision_score

ROOT = Path(__file__).resolve().parents[1]
PROB_PATH = ROOT / "results" / "advanced_test_probabilities.csv"
DHAI_PATH = ROOT / "data" / "processed" / "national_dhai_results.csv"
RESULT_DIR = ROOT / "results"

B = 5000
SEED = 42

MODELS = {
    "Logistic Regression": "logistic_regression",
    "Decision Tree": "decision_tree",
    "Random Forest": "random_forest",
    "Gradient Boosting": "gradient_boosting",
    "MLP": "mlp",
}

# --------------------------------------------------
# 1. Load model outputs and attach year-t baseline
# --------------------------------------------------

probs = pd.read_csv(PROB_PATH)
dhai = pd.read_csv(DHAI_PATH, usecols=["unit_id", "year", "underserved", "D_HAI_national"])
prev = dhai[dhai["year"] == "2020-21"].rename(columns={
    "underserved": "persist_pred", "D_HAI_national": "dhai_t"})

df = probs.merge(prev[["unit_id", "persist_pred", "dhai_t"]],
                 on="unit_id", how="left", validate="one_to_one")
assert df["persist_pred"].notna().all() and len(df) == 601

y = df["y_true"].to_numpy().astype(int)
persist_pred = df["persist_pred"].to_numpy().astype(int)
persist_score = -df["dhai_t"].to_numpy()          # lower D-HAI = higher risk

print("Test units:", len(y), "| underserved at t+1:", y.sum())
print(f"Persistence: F1 {f1_score(y, persist_pred):.4f} | "
      f"ROC-AUC (label) {roc_auc_score(y, persist_pred):.4f} | "
      f"ROC-AUC (D-HAI score) {roc_auc_score(y, persist_score):.4f} | "
      f"PR-AUC (D-HAI score) {average_precision_score(y, persist_score):.4f}")

# --------------------------------------------------
# 2. McNemar (exact binomial on discordant pairs)
# --------------------------------------------------


def holm(pvals):
    p = np.asarray(pvals, dtype=float)
    order = np.argsort(p)
    adj = np.empty_like(p)
    running = 0.0
    m = len(p)
    for rank, idx in enumerate(order):
        running = max(running, (m - rank) * p[idx])
        adj[idx] = min(1.0, running)
    return adj


mc_rows = []
for name, key in MODELS.items():
    pred = df[f"pred_{key}"].to_numpy().astype(int)
    m_ok, b_ok = pred == y, persist_pred == y
    n01 = int(np.sum(m_ok & ~b_ok))   # model right, persistence wrong
    n10 = int(np.sum(~m_ok & b_ok))   # model wrong, persistence right
    n_disc = n01 + n10
    p = binomtest(n01, n_disc, 0.5).pvalue if n_disc else 1.0
    mc_rows.append({
        "Model": name,
        "Model_errors": int((~m_ok).sum()),
        "Persistence_errors": int((~b_ok).sum()),
        "Model_right_persist_wrong": n01,
        "Model_wrong_persist_right": n10,
        "McNemar_exact_p": p,
    })
mc = pd.DataFrame(mc_rows)
mc["p_Holm"] = holm(mc["McNemar_exact_p"])
mc["Significant_0.05"] = mc["p_Holm"] < 0.05

# --------------------------------------------------
# 3. Paired bootstrap
# --------------------------------------------------

rng = np.random.default_rng(SEED)
n = len(y)
idx_all = rng.integers(0, n, size=(B, n))


def safe(metric, yt, s):
    # AUC metrics are undefined if a resample has a single class
    if yt.min() == yt.max():
        return np.nan
    return metric(yt, s)


def boot(fn):
    return np.array([fn(ix) for ix in idx_all])


# Baseline replicates (computed once, reused for every model -> paired)
base = {
    "F1": boot(lambda ix: f1_score(y[ix], persist_pred[ix], zero_division=0)),
    "ROC_AUC": boot(lambda ix: safe(roc_auc_score, y[ix], persist_score[ix])),
    "PR_AUC": boot(lambda ix: safe(average_precision_score, y[ix], persist_score[ix])),
    "ROC_AUC_label": boot(lambda ix: safe(roc_auc_score, y[ix], persist_pred[ix])),
}
base_point = {
    "F1": f1_score(y, persist_pred),
    "ROC_AUC": roc_auc_score(y, persist_score),
    "PR_AUC": average_precision_score(y, persist_score),
    "ROC_AUC_label": roc_auc_score(y, persist_pred),
}

boot_rows, ci_rows = [], []


def ci_row(name, metric, point, reps):
    lo, hi = np.nanpercentile(reps, [2.5, 97.5])
    return {"Model": name, "Metric": metric, "Point": point, "CI_low": lo, "CI_high": hi}


for metric in ("F1", "ROC_AUC", "PR_AUC"):
    label = "Persistence (D-HAI score)" if metric != "F1" else "Persistence"
    ci_rows.append(ci_row(label, metric, base_point[metric], base[metric]))
ci_rows.append(ci_row("Persistence (label)", "ROC_AUC", base_point["ROC_AUC_label"],
                      base["ROC_AUC_label"]))

for name, key in MODELS.items():
    pred = df[f"pred_{key}"].to_numpy().astype(int)
    prob = df[f"prob_{key}"].to_numpy()
    reps = {
        "F1": boot(lambda ix: f1_score(y[ix], pred[ix], zero_division=0)),
        "ROC_AUC": boot(lambda ix: safe(roc_auc_score, y[ix], prob[ix])),
        "PR_AUC": boot(lambda ix: safe(average_precision_score, y[ix], prob[ix])),
    }
    point = {
        "F1": f1_score(y, pred),
        "ROC_AUC": roc_auc_score(y, prob),
        "PR_AUC": average_precision_score(y, prob),
    }
    comparisons = [("F1", "F1", "Persistence (label)"),
                   ("ROC_AUC", "ROC_AUC_label", "Persistence (label)"),
                   ("ROC_AUC", "ROC_AUC", "Persistence (D-HAI score)"),
                   ("PR_AUC", "PR_AUC", "Persistence (D-HAI score)")]
    for m_metric, b_metric, b_name in comparisons:
        diff = reps[m_metric] - base[b_metric]
        diff = diff[~np.isnan(diff)]
        lo, hi = np.percentile(diff, [2.5, 97.5])
        # two-sided bootstrap p-value: how often the difference crosses zero
        p = min(1.0, 2 * min((diff <= 0).mean(), (diff >= 0).mean()))
        boot_rows.append({
            "Model": name, "Metric": m_metric, "Baseline": b_name,
            "Model_value": point[m_metric], "Baseline_value": base_point[b_metric],
            "Diff": point[m_metric] - base_point[b_metric],
            "Diff_CI_low": lo, "Diff_CI_high": hi, "Bootstrap_p": p,
            "CI_excludes_0": bool(lo > 0 or hi < 0),
        })
    for metric in ("F1", "ROC_AUC", "PR_AUC"):
        ci_rows.append(ci_row(name, metric, point[metric], reps[metric]))

bs = pd.DataFrame(boot_rows)
cis = pd.DataFrame(ci_rows)

mc.to_csv(RESULT_DIR / "significance_mcnemar.csv", index=False)
bs.to_csv(RESULT_DIR / "significance_bootstrap.csv", index=False)
cis.to_csv(RESULT_DIR / "significance_metric_cis.csv", index=False)

pd.set_option("display.width", 220)
print("\n=== McNemar (hard labels, model vs persistence) ===")
print(mc.round(4).to_string(index=False))
print(f"\n=== Paired bootstrap, B={B}: model - baseline ===")
print(bs.round(4).to_string(index=False))
print("\n=== 95% bootstrap CI per metric ===")
print(cis.round(4).to_string(index=False))
