"""Can FlakeGuard do better on an UNSEEN project? (002, step 3)

Leave-one-project-out (LOPO) over the 27 FlakeFlagger projects, comparing:
  * class weighting  : balanced_subsample (001 model) vs none
  * feature scaling  : raw (001) vs per-project rank / z-score / raw+rank
  * decision threshold: fixed 0.5 (001) vs chosen per held-out project from the precision-recall
                        curve of inner out-of-fold predictions on the OTHER 26 projects only
  * model family     : random forest vs logistic regression vs histogram gradient boosting

Writes outputs/lopo_tuning.json and outputs/lopo_tuning.png.
Run:  cd src && python lopo_tuning.py            (~20-40 min on an 8 GB M2)
      python lopo_tuning.py --quick              (fewer trees, for a smoke test)
"""
import argparse
import json
import time

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from common import OUT, feature_columns, load
from generalisation import per_project_normalise, project_constant_features, run_lopo, scores

SEED = 42
N_TREES = 400


def make_rf(class_weight="balanced_subsample", n_trees=None):
    def factory(seed: int = SEED):
        return RandomForestClassifier(n_estimators=n_trees or N_TREES, min_samples_leaf=2,
                                      class_weight=class_weight, n_jobs=-1, random_state=seed)
    return factory


def make_logreg(seed: int = SEED):
    return make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000, class_weight="balanced"))


def make_hgb(seed: int = SEED):
    return HistGradientBoostingClassifier(class_weight="balanced", random_state=seed)


def configs(n_trees):
    rf_bal, rf_none = make_rf("balanced_subsample", n_trees), make_rf(None, n_trees)
    return [
        # name,                                   model,       features
        ("RF balanced, raw features (001)",       rf_bal,      "raw"),
        ("RF no weighting, raw features",         rf_none,     "raw"),
        ("RF balanced, per-project rank",         rf_bal,      "rank"),
        ("RF balanced, per-project z-score",      rf_bal,      "zscore"),
        ("RF balanced, raw + per-project rank",   rf_bal,      "raw+rank"),
        ("RF no weighting, per-project rank",     rf_none,     "rank"),
        ("Logistic regression, raw features",     make_logreg, "raw"),
        ("Gradient boosting, raw features",       make_hgb,    "raw"),
    ]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true", help="50 trees, for a smoke test")
    args = ap.parse_args()
    n_trees = 50 if args.quick else N_TREES

    df = load()
    X, y, groups = df[feature_columns(df)].fillna(0), df["label"].values, df["project"].values
    const = project_constant_features(X, groups)
    print(f"{len(df):,} tests | {y.sum()} flaky | {len(set(groups))} projects | {X.shape[1]} features")
    print(f"Features constant within every project (identify the project): {const}")

    results = {"n_tests": int(len(df)), "n_flaky": int(y.sum()), "n_projects": int(len(set(groups))),
               "project_constant_features": const, "n_trees": n_trees, "configs": {}}
    for name, factory, feats in configs(n_trees):
        t0 = time.time()
        Xf = per_project_normalise(X, groups, feats)
        out = run_lopo(factory, Xf, y, groups, tune_threshold=True, inner_splits=3)
        fixed = scores(y, out["prob"], 0.5)
        tuned = scores(y, out["prob"], out["threshold"])
        thr = np.array(list(out["per_project"].values()))
        results["configs"][name] = {
            "features": feats,
            "lopo_threshold_0.5": fixed,
            "lopo_threshold_tuned": tuned,
            "tuned_threshold_median": float(np.median(thr)),
            "tuned_threshold_range": [float(thr.min()), float(thr.max())],
            "tuned_threshold_per_project": {k: round(v, 4) for k, v in out["per_project"].items()},
            "inner_validation_f1_mean": float(np.mean(list(out["inner_f1"].values()))),
            "seconds": round(time.time() - t0, 1),
        }
        print(f"  {name:38s} F1@0.5={fixed['f1']:.3f} (P={fixed['precision']:.3f} R={fixed['recall']:.3f})  "
              f"F1@tuned={tuned['f1']:.3f} (P={tuned['precision']:.3f} R={tuned['recall']:.3f}, "
              f"thr median {np.median(thr):.2f}, inner F1 {results['configs'][name]['inner_validation_f1_mean']:.3f})  PR-AUC={fixed['pr_auc']:.3f}  [{time.time() - t0:.0f}s]",
              flush=True)

    # Per-project normalisation must not cost much on KNOWN projects either: 10-fold CV check.
    skf = StratifiedKFold(n_splits=10, shuffle=True, random_state=SEED)
    results["cv_check"] = {}
    for feats in ["raw", "rank"]:
        Xf = per_project_normalise(X, groups, feats)
        prob = cross_val_predict(make_rf("balanced_subsample", n_trees)(), Xf, y, cv=skf,
                                 method="predict_proba", n_jobs=1)[:, 1]
        results["cv_check"][feats] = scores(y, prob, 0.5)
        print(f"  10-fold CV, RF balanced, {feats:5s}: F1={results['cv_check'][feats]['f1']:.3f} "
              f"PR-AUC={results['cv_check'][feats]['pr_auc']:.3f}", flush=True)

    base = results["configs"]["RF balanced, raw features (001)"]
    rf_names = [n for n in results["configs"] if n.startswith("RF")]
    # Select on INNER validation F1 (training projects only), not on the held-out LOPO score.
    best = max(rf_names, key=lambda n: results["configs"][n]["inner_validation_f1_mean"])
    best_outer = max(rf_names, key=lambda n: results["configs"][n]["lopo_threshold_tuned"]["f1"])
    results["selected"] = {
        "config": best,
        "reason": "highest mean inner-validation F1 (other projects only) among random-forest variants",
        "best_on_held_out_lopo": best_outer,
        "agrees_with_held_out": best == best_outer,
        "lopo_f1_001": base["lopo_threshold_0.5"]["f1"],
        "lopo_f1_selected": results["configs"][best]["lopo_threshold_tuned"]["f1"],
    }
    (OUT / "lopo_tuning.json").write_text(json.dumps(results, indent=2))
    print(f"\nSelected: {best}  (LOPO F1 {base['lopo_threshold_0.5']['f1']:.3f} -> "
          f"{results['selected']['lopo_f1_selected']:.3f})")
    plot(results)
    print(f"Saved {OUT / 'lopo_tuning.json'} and {OUT / 'lopo_tuning.png'}")


def plot(results: dict) -> None:
    names = list(results["configs"])
    f_fixed = [results["configs"][n]["lopo_threshold_0.5"]["f1"] for n in names]
    f_tuned = [results["configs"][n]["lopo_threshold_tuned"]["f1"] for n in names]
    pr_auc = [results["configs"][n]["lopo_threshold_0.5"]["pr_auc"] for n in names]
    y = np.arange(len(names))[::-1]
    fig, ax = plt.subplots(figsize=(10, 5.2))
    h = 0.27
    for off, vals, label, color in [(h, f_fixed, "F1, threshold 0.5", "#9aa5b1"),
                                    (0, f_tuned, "F1, nested tuned threshold", "#e8743b"),
                                    (-h, pr_auc, "PR-AUC (threshold-free)", "#5b8def")]:
        bars = ax.barh(y + off, vals, h, label=label, color=color)
        ax.bar_label(bars, fmt="%.2f", fontsize=7.5, padding=2)
    ax.set_yticks(y, names, fontsize=9)
    ax.set_xlim(0, max(max(f_tuned), max(pr_auc), max(f_fixed)) * 1.25)
    ax.axvline(results["n_flaky"] / results["n_tests"], color="#555", ls=":", lw=1)
    ax.text(results["n_flaky"] / results["n_tests"], len(names) - 0.55, " chance PR-AUC (3.6%)", fontsize=7.5, color="#555")
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False, fontsize=8.5, loc="lower right")
    fig.suptitle("Unseen projects (leave-one-project-out, 27 projects): what helps?", fontsize=12)
    fig.tight_layout()
    fig.savefig(OUT / "lopo_tuning.png", dpi=200)
    plt.close(fig)


if __name__ == "__main__":
    main()
