"""NFR-4: no developer name, email or username survives ingestion into features, saved model
inputs, model files, logs or dashboard data. Uses the synthetic sample in data/sample_ci/."""
import json
import logging
import re
from pathlib import Path

import joblib
import pandas as pd
import pytest
from sklearn.ensemble import RandomForestClassifier

import ingest_ci
from pseudonymise import ENV_VAR, Pseudonymiser

SAMPLE = Path(__file__).resolve().parents[1] / "data" / "sample_ci"
KEY = bytes(range(32))


def identities() -> set[str]:
    """Every identifying string in the raw input: names, first names, emails, usernames,
    non-default branch names and raw commit SHAs."""
    found = set()
    for row in ingest_ci.read_runs(SAMPLE):
        name = row["commit_author_name"]
        found |= {name, name.split()[0], row["commit_author_email"], row["triggered_by"],
                  row["commit_sha"]}
        if row["branch"] != "main":
            found.add(row["branch"])
    return found


def leaks(text: str, needles: set[str]) -> list[str]:
    return [n for n in needles if re.search(rf"(?<![\w-]){re.escape(n)}(?![\w-])", text, re.I)]


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    out = tmp_path_factory.mktemp("out")
    meta = ingest_ci.ingest(SAMPLE, out, key=KEY)
    return out, meta


def test_input_really_contains_identities():
    """Guard against a vacuous test: the raw input must contain what we look for."""
    ids = identities()
    raw = (SAMPLE / "runs.csv").read_text() + (SAMPLE / "junit" / "run-0001.xml").read_text()
    assert len(ids) > 20 and "dev-alice@example.com" in ids
    assert leaks(raw, ids)
    assert "dev-" in (SAMPLE / "junit" / "run-0001.xml").read_text()  # properties, hostname, paths


def test_no_identity_in_any_output_file(run):
    out, _ = run
    files = sorted(out.iterdir())
    assert {f.name for f in files} == {"ci_history.csv", "ci_features.csv", "ci_ingest_meta.json"}
    for f in files:
        assert leaks(f.read_text(), identities()) == [], f.name


def test_history_is_minimised(run):
    out, _ = run
    history = pd.read_csv(out / "ci_history.csv")
    assert list(history.columns) == ingest_ci.HISTORY_COLUMNS
    assert history.author_ref.str.fullmatch(r"dev_[0-9a-f]{16}").all()
    assert history.trigger_ref.str.fullmatch(r"usr_[0-9a-f]{16}").all()
    assert history.commit_ref.str.fullmatch(r"c_[0-9a-f]{16}").all()
    assert history.run_date.str.fullmatch(r"\d{4}-\d{2}-\d{2}").all()  # no time of day


def test_features_carry_no_identity_or_pseudonym(run):
    out, _ = run
    feats = pd.read_csv(out / "ci_features.csv")
    assert list(feats.columns) == ingest_ci.FEATURE_COLUMNS
    text = feats.to_csv(index=False)
    assert not re.search(r"\b(dev|usr|c)_[0-9a-f]{16}\b", text)
    assert not any(re.search(r"author|email|name|user|trigger|branch|ref", c) for c in feats.columns)


def test_saved_model_inputs_and_model_file_carry_no_identity(run, tmp_path):
    out, _ = run
    feats = pd.read_csv(out / "ci_features.csv")
    X = feats.drop(columns=["test_id", "last_run_date", "history_flaky"])
    X.to_csv(tmp_path / "model_input.csv", index=False)
    model = RandomForestClassifier(n_estimators=10, random_state=0).fit(X, feats.history_flaky)
    joblib.dump(model, tmp_path / "model.joblib")
    blob = (tmp_path / "model.joblib").read_bytes().decode("latin-1")
    assert leaks((tmp_path / "model_input.csv").read_text(), identities()) == []
    assert leaks(blob, identities()) == []


def test_logs_and_stdout_carry_no_identity(tmp_path, monkeypatch, caplog, capsys):
    monkeypatch.setenv(ENV_VAR, KEY.hex())
    with caplog.at_level(logging.DEBUG):
        assert ingest_ci.main([str(SAMPLE), str(tmp_path)]) == 0
    text = caplog.text + capsys.readouterr().out
    assert "ingested 40 runs" in text
    assert leaks(text, identities()) == []
    assert KEY.hex() not in text


def test_dashboard_data_has_no_per_developer_view(run):
    out, _ = run
    view = ingest_ci.dashboard_view(pd.read_csv(out / "ci_features.csv"))
    assert list(view.columns) == ingest_ci.FEATURE_COLUMNS
    assert view.test_id.is_unique  # one row per test, never per developer
    assert leaks(view.to_csv(index=False), identities()) == []


def test_fails_closed_without_key(tmp_path, monkeypatch, caplog):
    monkeypatch.delenv(ENV_VAR, raising=False)
    monkeypatch.setattr("pseudonymise.ROOT", tmp_path)  # and no .env file either
    assert ingest_ci.main([str(SAMPLE), str(tmp_path / "out")]) == 2
    assert "not set" in caplog.text
    assert not (tmp_path / "out").exists()  # nothing written


def test_history_features_separate_flaky_from_regression(run):
    out, _ = run
    feats = pd.read_csv(out / "ci_features.csv").set_index("test_id")
    assert feats.loc["com.example.shop.CacheRegistryTest#concurrentPutsAreVisible", "history_flaky"] == 1
    # a genuine regression fails consistently on its commits: failures but no same-commit flips
    regression = feats.loc["com.example.shop.InvoiceFormatterTest#roundsHalfEven"]
    assert regression.failures > 0 and regression.history_flaky == 0
    assert feats.loc["com.example.shop.OrderServiceTest#createsOrder", "failures"] == 0


def test_controller_with_key_can_answer_rights_request(run):
    out, _ = run
    history = pd.read_csv(out / "ci_history.csv")
    rows = ingest_ci.find_subject(history, "dev-alice@example.com", KEY)
    alice_runs = sum(r["commit_author_email"] == "dev-alice@example.com"
                     for r in ingest_ci.read_runs(SAMPLE))
    assert len(rows) == alice_runs * 12
    assert ingest_ci.find_subject(history, "dev-alice@example.com", bytes(range(2, 34))).empty


def test_meta_records_key_fingerprint_not_key(run):
    out, meta = run
    saved = json.loads((out / "ci_ingest_meta.json").read_text())
    assert saved["key_id"] == Pseudonymiser(KEY).key_id and KEY.hex() not in json.dumps(saved)


def test_rendered_dashboard_shows_no_identity():
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(SAMPLE.parents[1] / "app.py"), default_timeout=120).run()
    assert not at.exception
    section = [e for e in at.expander if e.label.startswith("CI history")][0]
    shown = section.dataframe[0].value
    assert list(shown.columns) == ingest_ci.FEATURE_COLUMNS
    page = shown.to_csv(index=False) + " ".join(m.value for m in at.markdown) + \
        " ".join(c.value for c in at.caption)
    assert leaks(page, identities()) == []
