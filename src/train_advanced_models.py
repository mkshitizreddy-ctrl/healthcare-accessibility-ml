# National Healthcare Accessibility Project
# Adds two substantially different model families to the existing comparison:
# 4. Gradient Boosting (HistGradientBoostingClassifier, ensemble of boosted trees)
# 5. Multi-layer Perceptron (MLPClassifier, neural network)
#
# Same protocol as train_temporal_models.py:
#   - chronological split (train 2019-20 -> 2020-21, test 2020-21 -> 2021-22)
#   - GridSearchCV, 5-fold stratified CV on the training period only,
#     scored by average precision
#   - the test set is touched once, after tuning
#
# It also re-runs the three existing models with the same grids so that
# CV mean +/- std is reported for all five in one table.
# It does NOT overwrite the outputs of train_temporal_models.py.
#
# Outputs:
#   results/advanced_model_comparison.csv    test metrics + CV mean/std, 5 models
#   results/advanced_cv_summary.csv          CV mean/std/time for every model
#   results/advanced_best_parameters.json
#   results/advanced_test_probabilities.csv  per-unit test probabilities (used by
#                                            significance_tests.py)
#   models/gradient_boosting.joblib, models/mlp.joblib

from pathlib import Path
import json
import time

import joblib
import numpy as np
import pandas as pd

from sklearn.model_selection import GridSearchCV, StratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from sklearn.linear_model import LogisticRegression
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import RandomForestClassifier, HistGradientBoostingClassifier
from sklearn.neural_network import MLPClassifier

from sklearn.metrics import (
    accuracy_score, precision_score, recall_score, f1_score,
    roc_auc_score, average_precision_score, balanced_accuracy_score,
    confusion_matrix,
)

ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "data" / "processed" / "national_temporal_ml_dataset.csv"
MODEL_DIR = ROOT / "models"
RESULT_DIR = ROOT / "results"
MODEL_DIR.mkdir(exist_ok=True)
RESULT_DIR.mkdir(exist_ok=True)

# --------------------------------------------------
# 1. Data (identical split to train_temporal_models.py)
# --------------------------------------------------

data = pd.read_csv(DATA_PATH)
train = data[(data["year_t"] == "2019-20") & (data["year_tp1"] == "2020-21")].copy()
test = data[(data["year_t"] == "2020-21") & (data["year_tp1"] == "2021-22")].copy()

features = [
    "sub_centres_per_100k_t",
    "phcs_per_100k_t",
    "chcs_per_100k_t",
    "sub_divisional_hospital_per_100k_t",
    "district_hospital_per_100k_t",
]
target = "underserved_tp1"

X_train, y_train = train[features], train[target].astype(int)
X_test, y_test = test[features], test[target].astype(int)
print("Training records:", len(X_train), "| Testing records:", len(X_test))

cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)

# --------------------------------------------------
# 2. Models and grids
#    LR / DT / RF grids copied from train_temporal_models.py
# --------------------------------------------------

models = {
    "Logistic Regression": {
        "pipeline": Pipeline([
            ("scaler", StandardScaler()),
            ("model", LogisticRegression(max_iter=3000, random_state=42)),
        ]),
        "params": {
            "model__C": [0.01, 0.1, 1, 10, 100],
            "model__class_weight": [None, "balanced"],
        },
    },
    "Decision Tree": {
        "pipeline": Pipeline([("model", DecisionTreeClassifier(random_state=42))]),
        "params": {
            "model__criterion": ["gini", "entropy"],
            "model__max_depth": [3, 5, 8, None],
            "model__min_samples_leaf": [5, 10, 20],
            "model__class_weight": [None, "balanced"],
        },
    },
    "Random Forest": {
        "pipeline": Pipeline([("model", RandomForestClassifier(
            n_estimators=300, random_state=42, n_jobs=-1))]),
        "params": {
            "model__max_depth": [5, 8, 12, None],
            "model__min_samples_leaf": [2, 5, 10],
            "model__max_features": ["sqrt", None],
            "model__class_weight": [None, "balanced"],
        },
    },
    "Gradient Boosting": {
        # Trees are scale-invariant, so no scaler
        "pipeline": Pipeline([("model", HistGradientBoostingClassifier(
            max_iter=300, early_stopping=False, random_state=42))]),
        "params": {
            "model__learning_rate": [0.03, 0.1, 0.3],
            "model__max_depth": [3, 5, None],
            "model__min_samples_leaf": [10, 20],
            "model__l2_regularization": [0.0, 1.0],
            "model__class_weight": [None, "balanced"],
        },
    },
    "MLP": {
        # Neural nets need scaled inputs; scaler is inside the pipeline so it is
        # refit on each CV training fold (no leakage)
        "pipeline": Pipeline([
            ("scaler", StandardScaler()),
            ("model", MLPClassifier(
                max_iter=2000, early_stopping=True, validation_fraction=0.15,
                n_iter_no_change=30, random_state=42)),
        ]),
        "params": {
            "model__hidden_layer_sizes": [(16,), (32,), (32, 16), (64, 32)],
            "model__alpha": [1e-4, 1e-3, 1e-2, 1e-1],
            "model__learning_rate_init": [1e-3, 1e-2],
        },
    },
}

# --------------------------------------------------
# 3. Tune, then evaluate once on test
# --------------------------------------------------

results, cv_rows, best_parameters = [], [], {}
probs = pd.DataFrame({
    "unit_id": test["unit_id"].values,
    "state": test["state"].values,
    "y_true": y_test.values,
})

for name, cfg in models.items():
    print("\n" + "=" * 60 + f"\nTraining: {name}\n" + "=" * 60)
    search = GridSearchCV(
        estimator=cfg["pipeline"], param_grid=cfg["params"],
        scoring="average_precision", cv=cv, n_jobs=-1, refit=True,
    )
    t0 = time.perf_counter()
    search.fit(X_train, y_train)
    elapsed = time.perf_counter() - t0

    i = search.best_index_
    cv_mean = search.cv_results_["mean_test_score"][i]
    cv_std = search.cv_results_["std_test_score"][i]
    n_combos = len(search.cv_results_["params"])

    model = search.best_estimator_
    pred = model.predict(X_test)
    prob = model.predict_proba(X_test)[:, 1]
    cm = confusion_matrix(y_test, pred, labels=[0, 1])

    row = {
        "Model": name,
        "CV_PR_AUC_mean": cv_mean,
        "CV_PR_AUC_std": cv_std,
        "Accuracy": accuracy_score(y_test, pred),
        "Precision": precision_score(y_test, pred, zero_division=0),
        "Recall": recall_score(y_test, pred, zero_division=0),
        "F1_Score": f1_score(y_test, pred, zero_division=0),
        "ROC_AUC": roc_auc_score(y_test, prob),
        "PR_AUC": average_precision_score(y_test, prob),
        "Balanced_Accuracy": balanced_accuracy_score(y_test, pred),
        "TN": int(cm[0, 0]), "FP": int(cm[0, 1]),
        "FN": int(cm[1, 0]), "TP": int(cm[1, 1]),
    }
    results.append(row)
    cv_rows.append({
        "Model": name, "Grid_size": n_combos, "CV_folds": cv.get_n_splits(),
        "CV_PR_AUC_mean": cv_mean, "CV_PR_AUC_std": cv_std,
        "Search_time_s": round(elapsed, 2),
    })
    best_parameters[name] = {k: (list(v) if isinstance(v, tuple) else v)
                             for k, v in search.best_params_.items()}

    key = name.lower().replace(" ", "_")
    probs[f"prob_{key}"] = prob
    probs[f"pred_{key}"] = pred

    # Only save the two new models; the other three are owned by
    # train_temporal_models.py and are left untouched
    if name in ("Gradient Boosting", "MLP"):
        joblib.dump(model, MODEL_DIR / f"{key}.joblib")

    print(f"CV PR-AUC: {cv_mean:.4f} +/- {cv_std:.4f}  ({n_combos} combos, {elapsed:.1f}s)")
    print("Best params:", search.best_params_)
    print(f"Test F1 {row['F1_Score']:.4f} | ROC-AUC {row['ROC_AUC']:.4f} | PR-AUC {row['PR_AUC']:.4f}")
    print("Confusion matrix:\n", cm)

# --------------------------------------------------
# 4. Save
# --------------------------------------------------

res = pd.DataFrame(results).sort_values("PR_AUC", ascending=False)
res.to_csv(RESULT_DIR / "advanced_model_comparison.csv", index=False)
pd.DataFrame(cv_rows).to_csv(RESULT_DIR / "advanced_cv_summary.csv", index=False)
probs.to_csv(RESULT_DIR / "advanced_test_probabilities.csv", index=False)
with open(RESULT_DIR / "advanced_best_parameters.json", "w") as f:
    json.dump(best_parameters, f, indent=4)

pd.set_option("display.width", 200)
print("\n" + "=" * 60 + "\nFIVE-MODEL COMPARISON (test 2020-21 -> 2021-22)\n" + "=" * 60)
print(res.round(4).to_string(index=False))
print("\nCV summary:")
print(pd.DataFrame(cv_rows).round(4).to_string(index=False))
