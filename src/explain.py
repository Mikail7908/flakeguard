"""Explain what drives FlakeGuard's predictions (permutation importance on a held-out split)."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from sklearn.inspection import permutation_importance
from sklearn.model_selection import train_test_split

from common import OUT, feature_columns, load
from train import SEED, rf

NICE = {
    "ExecutionTime": "Execution time",
    "projectSourceClassesCovered": "Production classes covered",
    "projectSourceLinesCovered": "Production lines covered",
    "numCoveredLines": "Lines covered by test",
    "testLength": "Test length (LOC)",
    "numAsserts": "Number of assertions",
    "num_third_party_libs": "Third-party libraries used",
    "fire-and-forget": "Smell: fire-and-forget (async)",
    "resource-optimism": "Smell: resource optimism",
    "test-run-war": "Smell: test run war (shared state)",
    "mystery-guest": "Smell: mystery guest (external file)",
    "conditional-test-logic": "Smell: conditional logic",
    "assertion-roulette": "Smell: assertion roulette",
    "eager-test": "Smell: eager test",
    "indirect-testing": "Smell: indirect testing",
}


def nice(col: str) -> str:
    if col.startswith("hIndexModificationsPerCoveredLine_window"):
        return f"Code churn of covered lines (last {col.rsplit('window', 1)[1]} commits)"
    return NICE.get(col, col)


def main() -> None:
    df = load()
    X, y = df[feature_columns(df)].fillna(0), df["label"].values
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.3, stratify=y, random_state=SEED)
    model = rf().fit(Xtr, ytr)
    pi = permutation_importance(model, Xte, yte, scoring="average_precision", n_repeats=10,
                                random_state=SEED, n_jobs=-1)
    imp = pd.Series(pi.importances_mean, index=[nice(c) for c in X.columns]).sort_values(ascending=False)
    imp.to_csv(OUT / "feature_importance.csv", header=["importance"])
    print(imp.head(10).round(4).to_string())

    top = imp.head(10)[::-1]
    fig, ax = plt.subplots(figsize=(9, 4.6))
    ax.barh(top.index, top.values, color="#e8743b")
    ax.set_xlabel("Drop in PR-AUC when the feature is shuffled (held-out 30%)")
    ax.spines[["top", "right"]].set_visible(False)
    fig.suptitle("What makes a test look flaky?  (permutation importance)", fontsize=12)
    fig.tight_layout()
    fig.savefig(OUT / "feature_importance.png", dpi=200)
    plt.close(fig)


if __name__ == "__main__":
    main()
