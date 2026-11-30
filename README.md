# Healthcare Accessibility ML

Explainable ML for Healthcare Accessibility Assessment and Underserved-District
Identification in India — M.Tech Advanced Machine Learning course project.

## Team
- Kshitiz Reddy (A26MTAI0008) — data collection & integration
- Yashovardhan Kushwaha (A26MTAI0005) — index & modeling
- M Pranit Kumar (A26MTAI0012) — explainability, visualization & writeup

## Current status

### Data pipeline: complete (national, all states and UTs, 2019-20 to 2021-22)

| File | Rows | What it is |
|---|---:|---|
| `data/processed/national_all_years_merged.csv` | 2,178 | District-year RHS facility counts joined to LGD and Census 2011. Includes Sikkim, added 2026-10-30. |
| `data/processed/national_all_years_2011units.csv` | 1,854 | **Modelling panel.** 618 Census-2011 boundary units × 3 years, 100% population coverage, `*_per_100k` features, quality flags. |
| `data/processed/national_t_to_tplus1_2011units.csv` | 1,236 | **Temporal t → t+1 pairs** on the same 618 units. |
| `data/processed/unit_population_2020.csv` | 618 | Harvard 2020 modelled population per unit. For sensitivity analysis only. |
| `data/processed/unit_membership.csv` | 640 | Unit → member Census-2011 districts. |

- **Why units instead of districts:** districts created after 2011 have no 2011 population, and their parent districts' per-capita values are biased downward. Re-aggregating to 2011 boundaries fixes both problems. See `DATA_SOURCES.md` §11.
- **Validation:** `src/audit_rhs_totals.py` reconciles every multi-district state-year against the RHS report's own "Total Districts" line. The data has 108 state-years (36 states/UTs × 3 years). All 102 that have a total line match; the other 6 are Chandigarh and Lakshadweep, single-district UTs with no total line to check (§14).
- **Flags:**
  - `is_urban_unit`: 10 metro units where RHS rural counts are about 0 by definition.
  - `known_anomaly`: 8 unit-years with documented source anomalies.
  - `pop2020_plausible`: 34 units whose 2020 estimates are likely misallocated by the source's boundary files.

  Flags mark rows; nothing is dropped (§12–13).
- The older district-level pairs file `data/processed/national_t_to_tplus1.csv` (1,267 pairs) has been removed; use `data/processed/national_t_to_tplus1_2011units.csv`. The stale copies of `national_all_years_merged.csv` (repo root, `clean_dataset/`, `Dashboard_App/`; no Sikkim) were removed on 30 Nov; the dashboard now reads `data/processed/`.

### Modelling: national results complete (owner: Yashovardhan, PR #9)

**D-HAI (national).** The five `*_per_100k` facility rates are min-max normalised using **2019-20 (baseline year) parameters only** and averaged with equal weights. A unit is labelled *underserved* when its D-HAI ≤ the baseline-year 25th percentile (0.0312). Urban units (30 rows) and known-anomaly unit-years (8 rows) are excluded, leaving 1,816 of 1,854 records. Outputs: `data/processed/national_dhai_results.csv` and `data/processed/national_dhai_metadata.json`.

**Task.** Predict whether a unit will be underserved in year t+1 from its five facility rates in year t.
- Train: 2019-20 → 2020-21 (600 units)
- Test: 2020-21 → 2021-22 (601 units, 142 underserved)

Five model families are compared: logistic regression (linear), decision tree, random forest and gradient boosting (`HistGradientBoostingClassifier`) as tree models/ensembles, and an MLP (neural network). Each is tuned with `GridSearchCV` (5-fold stratified CV, average-precision scoring, 10–72 combinations) on the training period only (`results/national_best_parameters.json`, `results/advanced_best_parameters.json`).

| Model (test set) | CV PR-AUC (mean ± std) | Accuracy | Precision | Recall | F1 | ROC-AUC | PR-AUC |
|---|---:|---:|---:|---:|---:|---:|---:|
| Random Forest | 0.965 ± 0.005 | 0.972 | 0.925 | 0.958 | 0.941 | 0.992 | 0.971 |
| Gradient Boosting | 0.969 ± 0.011 | 0.973 | 0.938 | 0.951 | 0.944 | 0.991 | 0.965 |
| Logistic Regression | 0.975 ± 0.018 | 0.962 | 0.922 | 0.915 | 0.919 | 0.990 | 0.963 |
| MLP | 0.977 ± 0.013 | 0.960 | 0.961 | 0.866 | 0.911 | 0.989 | 0.962 |
| Decision Tree | 0.898 ± 0.016 | 0.948 | 0.849 | 0.951 | 0.897 | 0.976 | 0.918 |
| Persistence (label at t) | – | 0.972 | 0.931 | 0.951 | 0.941 | 0.964 | 0.897 |
| Persistence (D-HAI score at t, for ranking) | – | 0.972 | 0.931 | 0.951 | 0.941 | 0.990 | 0.965 |

Sources: `results/advanced_model_comparison.csv` (LR/DT/RF reproduce `national_model_comparison.csv` exactly) and `results/significance_*.csv`.

**How to read this.**
- **No model is significantly better than persistence.** Tested on the 601 test units with exact McNemar tests (Holm-corrected) and paired bootstrap 95% CIs (5,000 resamples), `src/significance_tests.py`.
- **Labels:** persistence makes 17 errors. RF makes 17 (McNemar p = 1.00) and GB makes 16 (p = 1.00), which are genuine ties. LR (23) and MLP (24) are worse but not significantly. The decision tree (31) is significantly worse (Holm p = 0.013).
- **Ranking:** the earlier "RF ranks better (ROC-AUC 0.992 vs 0.964)" comparison scored persistence with its 0/1 label, which cannot rank. Ranking units by last year's D-HAI score instead gives persistence ROC-AUC 0.990 / PR-AUC 0.965. RF minus this baseline is +0.002 ROC-AUC (95% CI −0.002 to +0.006) and +0.006 PR-AUC (−0.009 to +0.025). GB, LR and MLP are also within noise; only the decision tree is significantly worse.
- **Why the labels are so persistent:** population is fixed at Census 2011, so year-to-year changes in the features come only from facility counts, which change little. One-year-ahead prediction therefore adds no measurable value over "same as last year"; this is a property of the data, not a modelling failure.

**Explainability and robustness**
- **SHAP (mean |SHAP|).** The most important feature is sub-centres per 100k (0.172), followed by PHCs (0.105), sub-divisional hospitals (0.071), CHCs (0.054) and district hospitals (0.019). Files: `results/shap_*`.
- **Errors.** 17 of 601 test units were misclassified (11 false positives, 6 false negatives). Listed in `results/national_misclassified_units.csv`.
- **Threshold sensitivity.** At the 20th, 25th and 30th percentiles, Random Forest F1 is 0.898, 0.941 and 0.943 (`results/threshold_sensitivity_results.csv`).
- **Anomaly sensitivity.** Keeping the 8 anomalous unit-years changes F1 from 0.941 to 0.943 (`results/anomaly_sensitivity_results.csv`).
- **Reproducibility.** `python src/reproduce_predictions.py` (run from the repo root) reloads `models/random_forest.joblib` and regenerates the test predictions.

Pipeline scripts in `src/`, in order (run from the repo root, e.g. `python src/national_dhai.py`): `national_dhai.py` → `validate_national_dhai.py` → `prepare_temporal_dataset.py` → `validate_temporal_split.py` → `train_temporal_models.py` → `evaluate_persistence_baseline.py` → `train_advanced_models.py` (adds GB + MLP, CV mean ± std for all five, ~3 min) → `significance_tests.py` (McNemar + bootstrap vs persistence, ~1 min) → `final_evaluation.py` → `shap_explainability.py` → `error_analysis.py` → `threshold_sensitivity.py` / `anomaly_sensitivity.py`.

**Population robustness.** `src/population_sensitivity.py` reruns the Random Forest with the Harvard 2020 population in place of the Census 2011 figure, for all units and for the 573 test units whose 2020 population is plausible. F1 is 0.941 (2011) vs 0.915 (2020) for all units, and 0.932 vs 0.927 for plausible units. ROC-AUC stays at about 0.99 in every case (`results/population_sensitivity/`). The larger F1 gap on all units is *associated with* the 34 units with implausible 2020 mappings, but this comparison does not establish that they cause it. The 2020 population is also applied retrospectively to every year, including the training years, so this is a sensitivity analysis of the denominator, not a realistic forecasting setup. Within that scope, the main conclusions (high ranking quality, a tie with persistence) are not sensitive to the choice of population.

### Visualisation / dashboard (owner: Pranit)

`Dashboard_App/ML_APP.py` is an exploratory facilities dashboard, not a prediction app. It reads `data/processed/national_all_years_merged.csv` directly (including Sikkim). Run it with `streamlit run Dashboard_App/ML_APP.py` or `Dashboard_App/run_dashboard.bat`.

## Reproducing the results

The modelling results can be reproduced from the committed CSVs alone; the RHS PDFs are needed **only** for the source audit (step 1). Run everything from the repo root.

```bash
pip install -r requirements.txt        # or: conda activate ai_env

# 1. (Optional) source audit: needs the three RHS PDFs in data/raw/rhs/ and pdftotext (poppler)
python src/audit_rhs_totals.py --pdf 2019-20=data/raw/rhs/RHS_2019-20.pdf     --pdf 2020-21=data/raw/rhs/RHS_2020-21.pdf --pdf 2021-22=data/raw/rhs/RHS_2021-22.pdf   # -> ALL RECONCILED

# 2. Data pipeline (from committed raw CSVs and data/processed/national_all_years_merged.csv)
python src/reaggregate_2011_units.py   # -> 618 units, pairs : 1236
python src/add_population_2020.py      # -> unit_population_2020.csv

# 3. Index, split, models, tests
python src/national_dhai.py
python src/validate_national_dhai.py
python src/prepare_temporal_dataset.py
python src/validate_temporal_split.py
python src/train_temporal_models.py
python src/evaluate_persistence_baseline.py
python src/train_advanced_models.py    # ~3 min
python src/significance_tests.py       # ~1 min
python src/plot_model_comparison.py

# 4. Evaluation, explainability, robustness
python src/final_evaluation.py
python src/shap_explainability.py
python src/error_analysis.py
python src/threshold_sensitivity.py
python src/anomaly_sensitivity.py
python src/population_sensitivity.py
python src/reproduce_predictions.py    # -> Predictions match: True
```

The district-level merge itself (`src/merge_pipeline.py`, RHS extract → LGD → Census) was run batch by batch on the transcribed RHS tables; its output is committed as `data/processed/national_all_years_merged.csv` (see `DATA_SOURCES.md` §9).

## Source files not in git

The three RHS PDFs (up to 30 MB each) are excluded by `.gitignore` (`*.pdf`), so **everyone who wants to rerun the audit must download them separately**. They are the Ministry of Health & Family Welfare, Statistics Division "Rural Health Statistics" reports (mohfw.gov.in). The exact copies we used come from the PARI library mirrors below. Save them in `data/raw/rhs/` under these exact names and check the MD5:

| Save as | Report (data as on) | Where we got it | MD5 | District tables (PDF pages) |
|---|---|---|---|---|
| `data/raw/rhs/RHS_2019-20.pdf` | RHS 2019-20 (31 Mar 2020) | PARI library, ruralindiaonline.org (scanned, no text layer) | `3cf1d35d183e922615c568fea340ee13` | 132–147 |
| `data/raw/rhs/RHS_2020-21.pdf` | RHS 2020-21 (31 Mar 2021) | https://archive.org/details/PARI.rural-health-statistics-2020-21 ("PDF" download) | `9a2b3e5d2b127c6f05ce0bb9a036b985` | 116–131 |
| `data/raw/rhs/RHS_2021-22.pdf` | RHS 2021-22 (31 Mar 2022) | https://archive.org/details/PARI.rural-health-statistics-2021-22 ("PDF" download) | `8acdf0937c0800f1dcb4dc62014b30a8` | 114–129 |

Check them with `certutil -hashfile <file> MD5` on Windows or `md5sum <file>` on Linux and macOS. A different download of the same report may have a different checksum; the audit will still say whether the totals reconcile. All other raw inputs (LGD, Census 2011, lineage, the Harvard 2020 xlsx) are committed.

## Folder structure

```
README.md  requirements.txt  report.pdf (to be added)
data/raw/          untouched source files
data/processed/    cleaned, merged and modelling tables
src/               all pipeline, modelling and evaluation scripts
notebooks/         analysis notebooks (pilot EDA, pilot D-HAI, national D-HAI)
models/            tuned models (.joblib)
results/           national result tables and plots; results/pilot/ = 5-state pilot
figures/           curated figures for the report and slides
Dashboard_App/     Streamlit facilities dashboard
submission/        report chapter drafts, slides, contribution statements
```

Run every script from the repo root (`python src/<script>.py`); scripts resolve their paths from the repo root, so they also work from any directory.

- `data/raw/` — untouched source files as downloaded (RHS PDFs, population data,
  LGD codes). Never edit files in here directly — always copy before
  cleaning.
- `data/processed/` — cleaned and merged tables. Key files:
  `national_all_years_2011units.csv` (modelling panel),
  `national_t_to_tplus1_2011units.csv` (temporal pairs) and
  `national_all_years_merged.csv` (district-level source). Per-batch and
  per-year intermediate files are kept for history and auditing.
- `src/` — pipeline code: `merge_pipeline.py` (RHS → LGD → Census join),
  `reaggregate_2011_units.py`, `add_population_2020.py`, `audit_rhs_totals.py`.
  Modelling: `national_dhai.py`, `train_temporal_models.py`, `train_advanced_models.py`,
  `significance_tests.py`, `final_evaluation.py`,
  `shap_explainability.py` and related scripts (see Modelling above).
- `notebooks/` — 5-state pilot EDA (`eda_pilot.ipynb`), pilot D-HAI and models
  (`d_hai_v1.ipynb`) and national D-HAI (`national_dhai_analysis.ipynb`).
  Run them with `notebooks/` as the working directory (Jupyter's default).
- `models/` — tuned models (`random_forest.joblib`, `logistic_regression.joblib`,
  `decision_tree.joblib`, `gradient_boosting.joblib`, `mlp.joblib`).
- `results/` — national evaluation tables, predictions, SHAP outputs and plots,
  written by the scripts in `src/`. `results/RESEARCH_QUESTIONS.md` answers the
  research questions. `results/pilot/` keeps the superseded 5-state pilot outputs.
- `figures/` — copies of the figures used in the report and slides
  (`figures/eda_pilot/` holds the pilot EDA plots).
- `DATA_SOURCES.md` — full source catalog, join methodology, crosswalk
  decisions, and known limitations/anomalies. Read this before touching
  the data.

## Core join key
District identity is matched using LGD (Local Government Directory) codes,
not district names, since names are inconsistent across sources and years.
State names must also match LGD's exact spelling (e.g. "Jammu And Kashmir",
not "Jammu & Kashmir") — a mismatch silently drops the whole state. See
`DATA_SOURCES.md` for real examples of silent errors this caught.
