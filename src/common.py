"""Shared data loading for FlakeGuard."""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "outputs"
OUT.mkdir(exist_ok=True)

ID_COLS = ["test_name", "project", "testClassName", "testMethodName"]
LABEL_COLS = ["flaky", "flaky_source"]

SMELLS = [
    "assertion-roulette", "conditional-test-logic", "eager-test", "fire-and-forget",
    "indirect-testing", "mystery-guest", "resource-optimism", "test-run-war",
]


def load() -> pd.DataFrame:
    """Return one row per test: features, labels and the empirical flake rate.

    Label: a test is *flaky* if EITHER
      * prior tools (iDFlakies / DeFlaker) flagged it  -> `flaky` in test_features.csv, OR
      * it both passed and failed across 10,000 reruns -> `IsFlaky` in test_results.csv.
    `flake_rate` = failing runs / total runs (NaN where no rerun data exists).
    """
    feats = pd.read_csv(RAW / "test_features.csv").drop(columns=["Unnamed: 0"])
    runs = pd.read_csv(RAW / "test_results.csv")
    runs["test_name"] = runs["Test"].str.replace("#", ".", regex=False).str.lower()
    runs = runs.drop_duplicates("test_name")
    runs["flake_rate"] = runs["NumFailingRuns"] / (runs["NumFailingRuns"] + runs["NumPassingRuns"])

    df = feats.merge(
        runs[["test_name", "IsFlaky", "NumFailingRuns", "NumPassingRuns", "flake_rate"]],
        on="test_name", how="left",
    )
    df["label"] = ((df["flaky"] == 1) | (df["IsFlaky"] == 1)).astype(int)
    return df


def feature_columns(df: pd.DataFrame) -> list[str]:
    exclude = set(ID_COLS + LABEL_COLS + ["IsFlaky", "NumFailingRuns", "NumPassingRuns",
                                          "flake_rate", "label"])
    return [c for c in df.columns if c not in exclude]
