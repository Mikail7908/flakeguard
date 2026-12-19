"""Schema checks on the committed result files that the dashboard and README rely on."""
import json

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


def test_cached_triage_matches_schema():
    triage = read("triage.json")
    triage.pop("_generated_by", None)
    assert triage
    for entry in triage.values():
        Triage.model_validate(entry)
