"""Regression: services.predictions used to fail when imported first (circular import with services.metrics)."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _imports(stmt: str):
    return subprocess.run([sys.executable, "-c", stmt], capture_output=True, text=True, cwd=ROOT)


def test_predictions_imports_on_its_own():
    r = _imports("import services.predictions as p; assert callable(p.rank_risks)")
    assert r.returncode == 0, r.stderr[-400:]


def test_metrics_imports_on_its_own_and_still_exposes_the_c4_functions():
    r = _imports("import services.metrics as m; assert callable(m.predict_dealer_risk) and callable(m.explain_prediction) and callable(m.rank_risks)")
    assert r.returncode == 0, r.stderr[-400:]


def test_unknown_attribute_still_raises():
    r = _imports("import services.metrics as m; m.nope")
    assert r.returncode != 0 and "AttributeError" in r.stderr
