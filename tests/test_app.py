"""Dashboard smoke test: the app runs and the triage tab shows model, latency, redaction and validation."""
from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

APP = Path(__file__).resolve().parents[1] / "app.py"


def test_dashboard_runs_and_triage_tab_reports_status():
    at = AppTest.from_file(str(APP), default_timeout=120).run()
    assert not at.exception
    labels = [m.label for m in at.metric]
    for label in ("Model", "Latency", "Redaction", "Output validation"):
        assert label in labels
    validation = next(m for m in at.metric if m.label == "Output validation")
    assert validation.value in ("passed", "needs review")
    assert any("never applies, runs or posts" in c.value for c in at.caption)
