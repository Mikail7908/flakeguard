"""Alternative solution: find flaky tests by RERUNNING the test suite.

Uses the empirical per-test failure rate from FlakeFlagger's 10,000 reruns to compute,
for K full-suite reruns, the expected share of flaky tests that would be caught
(a test is caught once it fails at least once: P = 1 - (1-p)^K) and the CPU time spent.
FlakeGuard's out-of-fold recall is plotted on the same axes: it needs no reruns at all.
"""
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from common import OUT

THRESHOLD = 0.5


def main() -> None:
    pred = pd.read_csv(OUT / "predictions.csv")
    flaky = pred[pred.label == 1].copy()
    flaky["flake_rate"] = flaky["flake_rate"].fillna(0.0)

    suite_hours = pred["ExecutionTime"].sum() / 3600          # one full rerun of all 27 projects
    never_fail = (flaky.flake_rate == 0).mean()
    median_p = flaky.loc[flaky.flake_rate > 0, "flake_rate"].median()

    ks = np.unique(np.logspace(0, 4, 60).astype(int))
    caught = [(1 - (1 - flaky.flake_rate) ** k).mean() for k in ks]
    cpu_hours = ks * suite_hours

    ml_recall = (flaky.risk >= THRESHOLD).mean()
    k_match = next((k for k, c in zip(ks, caught) if c >= ml_recall), None)
    ml_on_never = (flaky.loc[flaky.flake_rate == 0, "risk"] >= THRESHOLD).mean()

    summary = {
        "flaky_tests": int(len(flaky)),
        "suite_cpu_hours_per_rerun": round(suite_hours, 2),
        "median_failure_rate_of_flaky_tests": round(float(median_p), 5),
        "runs_to_expect_first_failure_at_median": round(1 / median_p),
        "share_never_failed_in_10000_reruns": round(float(never_fail), 3),
        "flakeguard_recall": round(float(ml_recall), 3),
        "flakeguard_recall_on_never_failed": round(float(ml_on_never), 3),
        "reruns_needed_to_match_flakeguard": int(k_match) if k_match else None,
        "cpu_hours_needed_to_match_flakeguard": round(k_match * suite_hours) if k_match else None,
        "max_rerun_recall_at_10000": round(float(caught[-1]), 3),
    }
    (OUT / "baseline.json").write_text(json.dumps(summary, indent=2))
    for k, v in summary.items():
        print(f"{k:42s} {v}")

    fig, ax = plt.subplots(figsize=(9, 4.6))
    ax.plot(cpu_hours, caught, color="#5b8def", lw=2.5, label="Rerun-based detection")
    ax.scatter([suite_hours * 0.5], [ml_recall], s=140, color="#e8743b", zorder=5,
               label="FlakeGuard (ML: one prediction pass, no reruns)")
    ax.axhline(ml_recall, color="#e8743b", ls=":", lw=1)
    if k_match:
        ax.annotate(f"≈{k_match:,} reruns\n≈{k_match * suite_hours:,.0f} CPU-hours\nto match FlakeGuard",
                    xy=(k_match * suite_hours, ml_recall), xytext=(25, 0.40),
                    arrowprops=dict(arrowstyle="->", color="#333"), fontsize=9)
    ax.axhline(1 - never_fail, color="#9aa5b1", ls="--", lw=1)
    ax.text(cpu_hours[0], 1 - never_fail + 0.02,
            f"Ceiling: {never_fail:.0%} of flaky tests never failed in 10,000 reruns", fontsize=8.5, color="#555")
    ax.set_xscale("log")
    ax.set_ylim(0, 1)
    ax.set_xlabel("CPU-hours spent rerunning the test suites (log scale)")
    ax.set_ylabel("Share of flaky tests found")
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False, loc="lower right")
    fig.suptitle("Finding flaky tests: rerunning vs predicting", fontsize=12)
    fig.tight_layout()
    fig.savefig(OUT / "rerun_vs_ml.png", dpi=200)
    plt.close(fig)


if __name__ == "__main__":
    main()
