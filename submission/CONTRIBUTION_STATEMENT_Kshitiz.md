# Individual Contribution Statement

**Course:** Advanced Machine Learning (2026AINT602), M.Tech AI
**Project:** Explainable ML for Healthcare Accessibility Assessment and Underserved-District Identification in India
**Repository:** github.com/mkshitizreddy-ctrl/healthcare-accessibility-ml
**Student:** Kshitiz Reddy .M (Reg. No. A26MTAI0008)
**Role:** Data collection and integration; repository maintainer

---

## 1. Team contributions

| Student | Reg. No. | Responsibility | Contribution |
|---|---|---|---|
| Kshitiz Reddy .M | A26MTAI0008 | Dataset design, collection, extraction, integration, quality control and data documentation; repository maintenance and PR review | 33.3% |
| Yashovardhan Kushwaha | A26MTAI0005 | D-HAI index construction, temporal ML task, model training and hyperparameter tuning, evaluation, SHAP and sensitivity analyses | 33.3% |
| M Pranit Kumar | A26MTAI0012 | Exploratory visualisation, dashboard (`ML_APP.py`), report write-up | 33.3% |
| | | **Total** | **100%** |

_Equal split (one third each; 33.3% is rounded). Subject to confirmation by all three members before submission._

## 2. What I did

### 2.1 Dataset design and source selection
- Chose the primary source: the Ministry of Health & Family Welfare **Rural Health Statistics (RHS)** reports for 2019-20, 2020-21 and 2021-22, Section II "District-wise Health Care Infrastructure" (sub-centres, PHCs, CHCs, sub-divisional hospitals, district hospitals).
- Chose the linking sources: the **Local Government Directory (LGD)** district list for stable district codes, and **Census 2011** district population as the per-capita denominator.
- Evaluated and rejected the National Health Profile as a source, and documented why manpower data could not be used (RHS reports it only at state level) (`DATA_SOURCES.md` §1, §8).

### 2.2 Data extraction from the government PDFs
- Extracted the district tables for every state and UT across all three years from scanned and OCR'd PDFs. This started with a 5-state pilot (629 rows, 16 Sep) and grew to the full national table (27 Sep).
- Checked each state's extracted rows against the report's own "Total Districts" line. In doing so I found and fixed fused rows, wrapped names, duplicated page blocks, two missing Telangana values and one Dadra & Nagar Haveli typo (§9).
- Wrote `src/audit_rhs_totals.py`, which reads every "Total Districts" line from the PDFs and reconciles it automatically with the dataset. The audit found that **Sikkim was missing in all three years**. I transcribed and added it, and all multi-district state-years now reconcile (§14).

### 2.3 Integration pipeline
- Wrote `src/merge_pipeline.py` (RHS → LGD → Census 2011). It joins on LGD/Census codes rather than names, uses an explicit reviewed crosswalk (206 rows), and writes non-exact matches to review files.
- **Disabled automatic fuzzy matching** after finding silent wrong matches (Faizabad → Firozabad, Sant Ravidas Nagar → Sant Kabir Nagar, Kamrup M/R collision). Fuzzy candidates are now recorded for review only (§3).
- Result: `data/processed/national_all_years_merged.csv`, with **2,178 district-year rows** (1,965 exact, 206 crosswalk, 0 fuzzy, 7 deliberately unmatched).

### 2.4 Fixing the population denominator (key data decision)
- Found that the 263 rows without population were not missing at random. They were districts created after 2011, and their parent districts were also biased, because post-split facility counts were being divided by the undivided 2011 population. For example, Adilabad showed 4.6 sub-centres per 100k instead of 16.6.
- Designed and wrote `src/reaggregate_2011_units.py`. It builds `data/raw/lineage/district_lineage.csv` (child → Census-2011 parent), merges linked districts into stable **Census-2011 boundary units** with union-find, and asserts that national facility totals are conserved.
- Result: **618 units × 3 years = 1,854 unit-years with 100% population coverage**, plus **1,236 t → t+1 pairs** (`data/processed/national_t_to_tplus1_2011units.csv`). These are the modelling inputs.
- Verified the medium-confidence lineage rows against LGD village-code blocks. This corrected Jangoan's parent to Warangal only (§11).

### 2.5 Data-quality flags and the alternative denominator
- Added `is_urban_unit` (10 metro units, where RHS rural counts are near zero by definition), `known_anomaly` (8 unit-years, including a Jharkhand 2020-21 error that I traced to the official report itself) and `rows_below_max`. Rows are flagged, not dropped (§10, §12).
- Mapped the Harvard Dataverse 2020 modelled district population to the 618 units (`src/add_population_2020.py`, 734 of 736 districts mapped). I also flagged 34 units with implausible growth (`pop2020_plausible`). The team used this file for the population-robustness experiment (§13).

### 2.6 Documentation and reproducibility
- Wrote `DATA_SOURCES.md` (source catalogue, join method, crosswalk decisions, limitations and anomalies, §1–14), `DATA_DICTIONARY.md`, and the data-pipeline and reproduction sections of `README.md`. These include RHS PDF checksums and download instructions, because the PDFs are not committed.
- Drafted Chapter 3 (Dataset Development) of the report (`data_section.tex`).

### 2.7 Repository maintenance
- Set up the repository structure (15 Sep). I review and merge team pull requests (PRs #1–#9, including the modelling PRs) and keep raw and processed data separate, as the brief requires.
- Git history: 37 of 48 commits on `main`, including 9 PR merges.

### 2.8 Modelling additions (30 Nov)
- Added gradient boosting and an MLP with the same grid-search and CV protocol, and reported CV mean ± std for all five models (`src/train_advanced_models.py`).
- Added exact McNemar tests and paired bootstrap confidence intervals for every model against the persistence baseline (`src/significance_tests.py`). This showed that the earlier ranking advantage came from scoring persistence with a 0/1 label.

## 3. My understanding of the rest of the project

- **Target:** the D-HAI is the equal-weighted mean of five min-max-normalised facility rates per 100k. Its parameters are fitted on 2019-20 only. A unit is *underserved* if its D-HAI is at or below the 2019-20 25th percentile (0.0312). Urban and anomaly rows are excluded, leaving 1,816 records.
- **Task:** predict whether a unit is underserved in year t+1 from its five rates in year t. The train set is 2019-20 → 2020-21 (600 units) and the test set is 2020-21 → 2021-22 (601 units, 142 positives), a chronological split.
- **Models:** logistic regression, decision tree, random forest, gradient boosting and an MLP, each tuned with `GridSearchCV` (5-fold stratified CV, average-precision scoring) on the training period only. They are compared with a persistence baseline (last year's label, and last year's D-HAI score for ranking).
- **Main finding:** no model is significantly better than persistence. On hard labels the random forest and gradient boosting tie with it (McNemar p = 1.00). Ranked by last year's D-HAI score, persistence reaches ROC-AUC 0.990, and every model's difference has a 95% bootstrap CI spanning zero. Labels are highly persistent because the denominator is fixed and facility counts change little. This follows directly from the dataset design.
- **Interpretation and robustness:** in SHAP, sub-centres per 100k dominate. The model made 17 errors out of 601. Results are stable across 20th to 30th percentile thresholds, with or without the anomalous rows, and with a 2011 or 2020 population denominator.

## 4. Declaration

I confirm that this statement accurately describes my contribution. All external data sources are cited in `DATA_SOURCES.md`, and no observations were fabricated.

Signature: ____________________  Date: ____________
