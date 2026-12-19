"""Train and evaluate the FlakeGuard flaky-test classifier.

Compares three approaches on the same data:
  1. Rule-based heuristic  - flag tests showing 'flaky-prone' test smells (non-ML alternative)
  2. Logistic regression   - simple ML baseline
  3. Random forest         - FlakeGuard model (as in FlakeFlagger, Alshammari et al. 2021)

Two evaluation protocols:
  * Stratified 10-fold CV          - tests from the same project can appear in train and test
  * Leave-one-project-out (LOPO)   - the realistic "brand-new repo" case

Out-of-fold predictions are saved so the dashboard never shows a test the model trained on.
"""
import json

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, confusion_matrix, f1_score,
                             precision_score, recall_score, roc_auc_score)
from sklearn.model_selection import LeaveOneGroupOut, StratifiedKFold, cross_val_predict
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from common import OUT, load, feature_columns

SEED = 42
THRESHOLD = 0.5


def rf() -> RandomForestClassifier:
    return RandomForestClassifier(n_estimators=400, min_samples_leaf=2, class_weight="balanced_subsample",
                                  n_jobs=-1, random_state=SEED)


def logreg():
    return make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000, class_weight="balanced"))


def scores(y, prob, pred) -> dict:
    return {
        "precision": precision_score(y, pred, zero_division=0),
        "recall": recall_score(y, pred, zero_division=0),
        "f1": f1_score(y, pred, zero_division=0),
        "roc_auc": roc_auc_score(y, prob) if prob is not None else None,
        "pr_auc": average_precision_score(y, prob) if prob is not None else None,
    }


def heuristic(df: pd.DataFrame) -> np.ndarray:
    """Hand-written rule a team might use without ML: async / shared-resource smells."""
    return ((df["fire-and-forget"] == 1) | (df["resource-optimism"] == 1) | (df["test-run-war"] == 1)).astype(int).values


def main() -> None:
    df = load()
    X, y, groups = df[feature_columns(df)].fillna(0), df["label"].values, df["project"].values
    print(f"{len(df):,} tests | {y.sum()} flaky ({y.mean():.2%}) | {df.project.nunique()} projects | {X.shape[1]} features")

    results = {}
    h = heuristic(df)
    results["Rule-based heuristic"] = {"cv": scores(y, None, h), "lopo": scores(y, None, h)}

    skf = StratifiedKFold(n_splits=10, shuffle=True, random_state=SEED)
    logo = LeaveOneGroupOut()
    oof = {}
    for name, make in [("Logistic regression", logreg), ("Random forest (FlakeGuard)", rf)]:
        results[name] = {}
        for proto, cv, kw in [("cv", skf, {}), ("lopo", logo, {"groups": groups})]:
            prob = cross_val_predict(make(), X, y, cv=cv, method="predict_proba", n_jobs=1, **kw)[:, 1]
            results[name][proto] = scores(y, prob, (prob >= THRESHOLD).astype(int))
            oof[(name, proto)] = prob
            print(f"  {name:28s} {proto:4s} " + " ".join(f"{k}={v:.3f}" for k, v in results[name][proto].items() if v is not None))
    print(f"  {'Rule-based heuristic':28s}      " + " ".join(f"{k}={v:.3f}" for k, v in results['Rule-based heuristic']['cv'].items() if v is not None))

    # --- save out-of-fold predictions for the dashboard / simulation ---
    best = oof[("Random forest (FlakeGuard)", "cv")]
    pred_df = df[["test_name", "project", "testClassName", "testMethodName", "label", "flake_rate",
                  "ExecutionTime"]].copy()
    pred_df["risk"] = best
    pred_df["risk_lopo"] = oof[("Random forest (FlakeGuard)", "lopo")]
    pred_df.to_csv(OUT / "predictions.csv", index=False)

    cm = confusion_matrix(y, (best >= THRESHOLD).astype(int))
    results["confusion_matrix_rf_cv"] = cm.tolist()
    (OUT / "metrics.json").write_text(json.dumps(results, indent=2))

    # --- final model on all data (feature importance lives in explain.py) ---
    model = rf().fit(X, y)
    joblib.dump({"model": model, "features": list(X.columns)}, OUT / "model.joblib")

    plot_comparison(results)
    print(f"\nConfusion matrix (RF, 10-fold): TN={cm[0,0]} FP={cm[0,1]} FN={cm[1,0]} TP={cm[1,1]}")
    print(f"Saved metrics, predictions, model and charts to {OUT}")


def plot_comparison(results: dict) -> None:
    names = ["Rule-based heuristic", "Logistic regression", "Random forest (FlakeGuard)"]
    metrics = ["precision", "recall", "f1"]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), sharey=True)
    colors = ["#9aa5b1", "#5b8def", "#e8743b"]
    for ax, proto, title in [(axes[0], "cv", "Known projects (10-fold CV)"),
                             (axes[1], "lopo", "Unseen projects (leave-one-project-out)")]:
        x = np.arange(len(metrics))
        for i, n in enumerate(names):
            vals = [results[n][proto][m] for m in metrics]
            bars = ax.bar(x + (i - 1) * 0.26, vals, 0.26, label=n, color=colors[i])
            ax.bar_label(bars, fmt="%.2f", fontsize=8, padding=2)
        ax.set_xticks(x, [m.capitalize() for m in metrics])
        ax.set_title(title, fontsize=11)
        ax.set_ylim(0, 1.05)
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].legend(frameon=False, fontsize=9, loc="upper left")
    fig.suptitle("Flaky-test prediction: FlakeGuard vs alternatives (26,619 tests, 27 projects)", fontsize=12)
    fig.tight_layout()
    fig.savefig(OUT / "model_comparison.png", dpi=200)
    plt.close(fig)


if __name__ == "__main__":
    main()
