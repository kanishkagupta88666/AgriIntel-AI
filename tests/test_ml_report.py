import json

from pipelines.report.build_ml_report import build


def test_ml_report_contains_only_existing_evidence(tmp_path):
    study = tmp_path / "study"
    study.mkdir()
    (study / "risk.json").write_text(json.dumps({"champion": "logistic", "test_pr_auc": 0.735}))
    out = tmp_path / "ml_evidence.html"
    build(study, out)
    text = out.read_text()
    assert "AgriIntel P0.3 ML Evidence" in text
    assert "risk.json" in text
    assert "0.735" in text
    assert "not an ML Readiness approval" in text
