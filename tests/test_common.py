"""Smoke tests for the shared loaders, using tiny synthetic CSVs (no dataset download)."""
import pandas as pd

import common


def write_raw(path):
    pd.DataFrame({
        "Unnamed: 0": [0, 1, 2],
        "test_name": ["a.one", "a.two", "a.three"],
        "project": ["p", "p", "p"],
        "testClassName": ["A", "A", "A"],
        "testMethodName": ["one", "two", "three"],
        "flaky": [1, 0, 0],
        "flaky_source": ["tool", "", ""],
        "testLength": [5, 6, 7],
    }).to_csv(path / "test_features.csv", index=False)
    pd.DataFrame({
        "Test": ["A#two", "A#three"],
        "IsFlaky": [1, 0],
        "NumFailingRuns": [1, 0],
        "NumPassingRuns": [9, 10],
    }).to_csv(path / "test_results.csv", index=False)


def test_load_labels_and_flake_rate(tmp_path, monkeypatch):
    write_raw(tmp_path)
    monkeypatch.setattr(common, "RAW", tmp_path)

    df = common.load().set_index("test_name")

    # flaky if flagged by a tool OR seen to flip during reruns
    assert df["label"].to_dict() == {"a.one": 1, "a.two": 1, "a.three": 0}
    assert df.loc["a.two", "flake_rate"] == 0.1
    assert pd.isna(df.loc["a.one", "flake_rate"])


def test_feature_columns_exclude_identifiers_and_labels(tmp_path, monkeypatch):
    write_raw(tmp_path)
    monkeypatch.setattr(common, "RAW", tmp_path)

    assert common.feature_columns(common.load()) == ["testLength"]
