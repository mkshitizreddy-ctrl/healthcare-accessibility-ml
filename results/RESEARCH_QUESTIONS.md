# Research questions and answers

These are the research questions for the report (Ch. 1 states them, Ch. 5 answers them, Ch. 6 discusses them). They use the same numbering as slide 2 of the presentation. Every number below comes from a file in `results/`, named next to it.

**Setting.** Predict whether a Census-2011 unit is *underserved* (D-HAI ≤ the 2019-20 25th percentile) in year t+1 from its five facility rates per 100k in year t. Chronological split: train 2019-20 → 2020-21 (600 units), test 2020-21 → 2021-22 (601 units, 142 underserved). All tuning uses 5-fold stratified CV on the training period only.

---

## Q1. Prediction: can facility rates in year t predict underserved status in year t+1?

**Answer: yes, with high accuracy.** All five tuned models reach test ROC-AUC between 0.976 and 0.992, and four of them have F1 ≥ 0.91.

| Model | CV PR-AUC (mean ± std) | Test F1 | ROC-AUC | PR-AUC | Errors (of 601) |
|---|---:|---:|---:|---:|---:|
| Gradient Boosting | 0.969 ± 0.011 | 0.944 | 0.991 | 0.965 | 16 |
| Random Forest | 0.965 ± 0.005 | 0.941 | 0.992 | 0.971 | 17 |
| Logistic Regression | 0.975 ± 0.018 | 0.919 | 0.990 | 0.963 | 23 |
| MLP | 0.977 ± 0.013 | 0.911 | 0.989 | 0.962 | 24 |
| Decision Tree | 0.898 ± 0.016 | 0.897 | 0.976 | 0.918 | 31 |

*Source:* `advanced_model_comparison.csv`, `advanced_cv_summary.csv`.

Points for the write-up:
- The model families differ little. A linear model is already within about 0.002 ROC-AUC of the best ensemble, so the decision boundary is close to linear in these five features.
- The best CV model (MLP) is not the best test model, and the CV standard deviations (0.005–0.018) are as large as the gaps between models. CV ranking alone should not be used to pick a winner.
- Most of the F1 differences come from where each model puts its threshold. For example, the MLP has the highest precision (0.961) but the lowest recall (0.866).

## Q2. Added value: does ML beat the naive "same as last year" persistence baseline?

**Answer: no, not measurably.** This is the central finding.

Persistence predicts that a unit's label at t+1 equals its label at t. It is evaluated in two ways:
- **As a 0/1 label**, for hard-label metrics: F1 0.941, 17 errors.
- **As last year's D-HAI score**, for ranking metrics: ROC-AUC 0.990, PR-AUC 0.965. A 0/1 label cannot rank units, so scoring persistence that way (ROC-AUC 0.964, PR-AUC 0.897) understates it. This is what made the earlier "RF ranks better" claim look true.

**Hard labels: exact McNemar test, Holm-corrected across five models** (`significance_mcnemar.csv`)

| Model | Errors | Model right, persistence wrong | Model wrong, persistence right | Holm p |
|---|---:|---:|---:|---:|
| Gradient Boosting | 16 | 2 | 1 | 1.00 |
| Random Forest | 17 | 2 | 2 | 1.00 |
| Logistic Regression | 23 | 1 | 7 | 0.28 |
| MLP | 24 | 6 | 13 | 0.50 |
| Decision Tree | 31 | 3 | 17 | **0.013** |

**Ranking: paired bootstrap, B = 5,000; model minus persistence (D-HAI score), 95% CI** (`significance_bootstrap.csv`)

| Model | ΔROC-AUC | ΔPR-AUC |
|---|---|---|
| Random Forest | +0.002 [−0.002, +0.006] | +0.006 [−0.009, +0.025] |
| Gradient Boosting | +0.001 [−0.002, +0.005] | −0.000 [−0.023, +0.020] |
| Logistic Regression | −0.000 [−0.002, +0.001] | −0.002 [−0.007, +0.003] |
| MLP | −0.001 [−0.004, +0.001] | −0.003 [−0.010, +0.002] |
| Decision Tree | **−0.013 [−0.025, −0.004]** | **−0.048 [−0.080, −0.022]** |

No model is significantly better than persistence on either labels or ranking, and the decision tree is significantly worse on both.

**Why.** The denominator is fixed at Census 2011, so year-to-year change in the features comes only from facility counts, which move very little. 584 of 601 test units keep their label, so last year's status is almost a sufficient statistic. This is a property of the data, not a failure of the models. It also defines the realistic use: a ranked watch-list of units near the cut-off, which persistence-by-D-HAI already provides. ML would only add value once inputs that genuinely change over time are available (newer population, more years, staffing).

## Q3. Drivers: which facility types drive the risk?

**Answer: primary care, mainly sub-centres and then PHCs.** Mean |SHAP| on the random forest, test set (`shap_feature_importance.csv`):

| Feature (per 100k) | Mean \|SHAP\| |
|---|---:|
| Sub-centres | 0.172 |
| PHCs | 0.105 |
| Sub-divisional hospitals | 0.071 |
| CHCs | 0.054 |
| District hospitals | 0.019 |

Low sub-centre density pushes a unit most strongly towards *underserved*. District hospitals matter least: 87% of units have at least one, and their normalised rate varies least.

Caution: the D-HAI weights all five rates equally after min-max scaling, so part of this ranking reflects how much each normalised rate varies across units. Sub-centres have by far the most spread (SD of normalised rate 0.098 in 2020-21, against 0.052–0.076 for the others). The model is recovering the structure of the index, which is expected, rather than discovering an external cause.

`permutation_importance.csv` is from the earlier pilot run (it includes `population` as a feature) and should not be cited for the national model.

## Q4. Robustness: do the results hold under other thresholds and population data?

**Answer: yes, within the limits noted below.** Ranking quality is stable everywhere (ROC-AUC 0.980–0.994). F1 moves only where the label itself changes.

| Check | Variant | RF F1 | ROC-AUC | Source |
|---|---|---|---|---|
| Threshold | P20 / P25 / P30 | 0.898 / 0.941 / 0.943 | 0.991 / 0.992 / 0.994 | `threshold_sensitivity_results.csv` |
| Anomalies | exclude vs keep 8 unit-years | 0.941 vs 0.943 | 0.992 vs 0.980 | `anomaly_sensitivity_results.csv` |
| Population | Census 2011 vs Harvard 2020, all 601 units | 0.941 vs 0.915 | 0.992 vs 0.990 | `population_sensitivity/` |
| Population | same, 573 plausible units | 0.932 vs 0.927 | 0.992 vs 0.990 | `population_sensitivity/` |

The 2020 population lowers F1 for all units (0.941 → 0.915), but most of that gap disappears on the 573 units whose 2020 estimate is plausible (0.932 vs 0.927). The drop is therefore *associated with* the 34 implausible mappings. This comparison does not prove they cause it, because the two samples also differ in which units they contain.

Two limits on how far this result goes:
- The 2020 population is applied retrospectively to all years, including training, so this is a sensitivity analysis of the denominator, not a realistic forecasting setup.
- Ranking quality (ROC-AUC about 0.99) does not change in any variant, so the main conclusions do not depend on the population source.

---

## Optional Q5 (if space allows): what does the search cost?

Grid sizes and wall-clock search times on one machine (`advanced_cv_summary.csv`):

| Model | Combinations | Time (s) |
|---|---:|---:|
| Decision Tree | 48 | 1.4 |
| MLP | 32 | 10.4 |
| Logistic Regression | 10 | 18.2 |
| Random Forest | 48 | 54.8 |
| Gradient Boosting | 72 | 74.0 |

Gradient boosting costs about 4× the logistic regression search, yet its test ROC-AUC is only 0.002 higher and the difference is not significant. On this problem, extra search effort and model complexity buy nothing measurable. A random-search or Optuna comparison would turn this into a full research question, but it is not needed for the brief.

## How to reproduce

```
conda run -n ai_env python src/train_advanced_models.py   # ~3 min
conda run -n ai_env python src/significance_tests.py      # ~1 min
```
