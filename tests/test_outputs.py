"""Schema checks on the committed result files that the dashboard and README rely on."""
import json

import pytest

from common import OUT
from llm_triage import Triage


def read(name):
    return json.loads((OUT / name).read_text())


def test_metrics_schema():
    metrics = read("metrics.json")
    for model in ["Rule-based heuristic", "Logistic regression", "Random forest (FlakeGuard)"]:
        for protocol in ["cv", "lopo"]:
            for key in ["precision", "recall", "f1"]:
                assert 0 <= metrics[model][protocol][key] <= 1
    (tn, fp), (fn, tp) = metrics["confusion_matrix_rf_cv"]
    assert tn + fp + fn + tp == 26_619


def triage_fields(entry):
    return {k: entry[k] for k in Triage.model_fields}


def test_cached_triage_matches_schema():
    triage = read("triage.json")
    triage.pop("_generated_by", None)
    assert triage
    for entry in triage.values():
        Triage.model_validate(triage_fields(entry))


def test_local_triage_results_are_validated():
    """Every 'ok' result passes the schema; anything else carries a review status, never a suggestion."""
    path = OUT / "triage_local.json"
    if not path.exists():
        pytest.skip("no local triage results committed yet")
    results = read("triage_local.json")
    assert results["_meta"]["host"].startswith(("http://127.", "http://localhost"))
    for name, entry in results.items():
        if name.startswith("_"):
            continue
        if entry["status"] == "ok":
            Triage.model_validate(triage_fields(entry))
        else:
            assert entry["status"] in ("needs-human-review", "error")
            assert "suggested_fix" not in entry
