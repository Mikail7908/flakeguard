"""Warm start: how much of a new project's own labelled history does FlakeGuard need? (002, step 2)

Tests the 001 claim "FlakeGuard trains on each organisation's own CI history". For every one of
the 27 projects in turn:
  train    = all OTHER projects + k% of this project's labelled tests (stratified, nested samples)
  evaluate = a fixed 60% of this project, never trained on, identical for every k at a given seed
for k in {0, 5, 10, 20, 40}% and several random seeds. Metrics are pooled over the 27 evaluation
sets (as the 001 LOPO figure was), then averaged over seeds; the spread is the seed-to-seed SD.

Configurations:
  * "001 model"  : RF balanced_subsample, raw features, threshold 0.5 (exactly as in 001)
  * "002 model"  : the configuration lopo_tuning.py selected on inner validation, with each
                   project's threshold chosen without that project's labels (needs lopo_tuning.json)

Writes outputs/warm_start.json and outputs/warm_start.png.
Run:  cd src && python warm_start.py                (5 seeds; ~30-60 min on an 8 GB M2)
      python warm_start.py --seeds 1 --quick        (smoke test)
"""
import argparse
import json
import time

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from common import OUT, feature_columns, load
from generalisation import per_project_normalise, run_warm_start, summarise_warm_start
from lopo_tuning import configs

KS = [0.0, 0.05, 0.10, 0.20, 0.40]
BASE = "RF balanced, raw features (001)"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=5)
    ap.add_argument("--quick", action="store_true", help="50 trees, for a smoke test")
    args = ap.parse_args()
    seeds = list(range(args.seeds))
    by_name = {n: (f, feats) for n, f, feats in configs(50 if args.quick else None)}

    df = load()
    X, y, groups = df[feature_columns(df)].fillna(0), df["label"].values, df["project"].values

    runs = {"001 model": (BASE, None)}
    tuning_path = OUT / "lopo_tuning.json"
    if tuning_path.exists():
        tuning = json.loads(tuning_path.read_text())
        sel = tuning["selected"]["config"]
        runs["002 model"] = (sel, tuning["configs"][sel]["tuned_threshold_per_project"])
    else:
        print("lopo_tuning.json not found: running the 001 model only")

    results = {"ks": KS, "seeds": seeds, "eval_share": 0.6, "configs": {}}
    cache = {}  # same model + features -> same predictions; only the threshold differs
    for label, (cfg, thresholds) in runs.items():
        factory, feats = by_name[cfg]
        print(f"{label}: {cfg}" + (" + per-project nested threshold" if thresholds else " + threshold 0.5"))
        t0 = time.time()
        if cfg not in cache:
            Xf = per_project_normalise(X, groups, feats)
            cache[cfg] = run_warm_start(factory, Xf, y, groups, KS, seeds, None,
                                        log=lambda m: print(m, flush=True))
        else:
            print("  (same model and features as above: reusing its predictions, new thresholds only)")
        pred = cache[cfg].copy()
        pred["threshold"] = pred.project.map(thresholds or {}).fillna(0.5)
        summary = summarise_warm_start(pred)
        results["configs"][label] = {"config": cfg, "threshold": "nested per project" if thresholds else 0.5,
                                     "seconds": round(time.time() - t0), "by_k": summary}
        for s in summary.values():
            print(f"  k={s['k']:4.0%}  F1={s['f1_mean']:.3f}±{s['f1_sd']:.3f}  P={s['precision_mean']:.3f}  "
                  f"R={s['recall_mean']:.3f}  PR-AUC={s['pr_auc_mean']:.3f}  "
                  f"per-project F1 median={s['per_project_f1_median']:.3f}", flush=True)

    (OUT / "warm_start.json").write_text(json.dumps(results, indent=2))
    plot(results)
    print(f"Saved {OUT / 'warm_start.json'} and {OUT / 'warm_start.png'}")


def plot(results: dict) -> None:
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.8), gridspec_kw={"width_ratios": [1, 1, 0.9]})
    colors = {"f1": "#e8743b", "pr_auc": "#7b5ea7", "precision": "#5b8def", "recall": "#3aa57a"}
    names = {"f1": "F1", "pr_auc": "PR-AUC", "precision": "Precision", "recall": "Recall"}
    styles = {"001 model": "-", "002 model": "--"}
    panels = [(axes[0], ["f1", "pr_auc"], "F1, and PR-AUC (threshold-free)"),
              (axes[1], ["precision", "recall"], "Precision and recall")]
    for ax, metrics, title in panels:
        for label, cfg in results["configs"].items():
            by_k = list(cfg["by_k"].values())
            ks = np.array([s["k"] for s in by_k]) * 100
            for m in metrics:
                if m == "pr_auc" and label != "001 model":
                    continue  # same predictions for both models: PR-AUC does not depend on the threshold
                mean = np.array([s[f"{m}_mean"] for s in by_k])
                sd = np.array([s[f"{m}_sd"] for s in by_k])
                ax.plot(ks, mean, styles.get(label, ":"), color=colors[m], marker="o", ms=4,
                        label=names[m] if m == "pr_auc" else f"{names[m]} ({label})")
                ax.fill_between(ks, mean - sd, mean + sd, color=colors[m], alpha=0.15, lw=0)
        ax.set_xlabel("Share of the new project's labelled tests in training (%)")
        ax.set_ylim(0, 1)
        ax.set_xticks([k * 100 for k in results["ks"]])
        ax.spines[["top", "right"]].set_visible(False)
        ax.legend(frameon=False, fontsize=8, loc="upper left")
        ax.set_title(title, fontsize=10)
    axes[0].set_ylabel(f"Pooled over 27 projects' held-out 60%\n(mean of {len(results['seeds'])} seeds, band ±1 SD)")

    ax = axes[2]
    label = "001 model"
    by_k = list(results["configs"][label]["by_k"].values())
    data = [list(s["per_project_f1"].values()) for s in by_k]
    ax.boxplot(data, tick_labels=[f"{s['k']:.0%}" for s in by_k], showfliers=True,
               medianprops={"color": "#e8743b"})
    ax.set_xlabel("Warm-start share k")
    ax.set_ylabel("F1 per project (mean over seeds)")
    ax.set_ylim(-0.02, 1.02)
    ax.spines[["top", "right"]].set_visible(False)
    ax.set_title(f"Spread across projects ({label})", fontsize=10)
    fig.suptitle("Warm start: adding a little of the new project's own labelled history", fontsize=12)
    fig.tight_layout()
    fig.savefig(OUT / "warm_start.png", dpi=200)
    plt.close(fig)


if __name__ == "__main__":
    main()
