"""Dashboard smoke test for the Generalisation tab (reads the committed outputs/*.json)."""
from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(not (ROOT / "outputs" / "warm_start.json").exists(), reason="warm-start results not generated")
def test_generalisation_tab_shows_cold_and_warm_start_f1():
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=120).run()
    assert not at.exception
    labels = [m.label for m in at.metric]
    assert "F1 on a brand-new repo (k = 0%)" in labels
    assert any(label.startswith("F1 after labelling") for label in labels)
    assert any("never saw" in c.value for c in at.caption)
