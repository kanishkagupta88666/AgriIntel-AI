"""Training pipeline, additivity of attributions, shortfall definitions and artifact immutability."""
import json
import stat

import numpy as np
import pandas as pd
import pytest

from models import explain, features, risk, train
from validation.leakage import LABEL_PREFIXES


def test_expected_shortfall_by_hand_and_independent_of_probability():
    # forecast 100, size base 100, residuals -0.1 and +0.1: revenue 90 or 110 against target 100 -> shortfalls 10 and 0
    es = train.expected_shortfall([100.0], [100.0], [100.0], [-0.1, 0.1])
    assert es[0] == pytest.approx(5.0)
    assert train.expected_shortfall([100.0], [150.0], [100.0], [0.0])[0] == 0.0
    assert np.isnan(train.expected_shortfall([np.nan], [100.0], [100.0], [0.0])[0])
    # with no residual spread the expected shortfall equals the projected shortfall max(target - forecast, 0)
    assert train.expected_shortfall([300.0], [120.0], [100.0], [0.0])[0] == pytest.approx(180.0)


def test_models_are_published_immutably_and_pointer_names_them(dev_models_root):
    root, r = dev_models_root
    a = json.loads((root / "gold" / "active.json").read_text())
    assert a["risk_model_id"] == r["risk_model_id"] and a["forecast_model_id"] == r["forecast_model_id"]
    assert set(a) == {"data_build_id", "as_of_date", "risk_model_id", "forecast_model_id", "index_id", "published_at"}
    for mid, files in ((r["risk_model_id"], ("model.joblib", "card.json", "predictions.parquet", "contributions.parquet")),
                       (r["forecast_model_id"], ("model.joblib", "card.json", "residuals.json"))):
        for f in files:
            mode = (root / "models" / mid / f).stat().st_mode
            assert not mode & (stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH), f
    assert not [p for p in (root / "models").iterdir() if p.name.startswith(".")]
    with pytest.raises(train.ModelPublishError, match="already published"):
        train._publish_dir(root, r["risk_model_id"], lambda d: None)


def test_pointer_refuses_models_from_another_data_build(dev_models_root):
    root, r = dev_models_root
    with pytest.raises(train.ModelPublishError, match="models were trained on"):
        train.set_model_ids(root, "some-other-build", "x", "y")


def test_predictions_follow_the_business_definitions(dev_models_root):
    root, r = dev_models_root
    p = r["predictions"]
    ok = p.target_usd.notna()
    assert np.allclose(p.projected_shortfall_usd[ok], np.maximum(p.target_usd[ok] - p.forecast_revenue_usd[ok], 0.0))
    assert p.projected_shortfall_usd[~ok].isna().all() and p.expected_shortfall_usd[~ok].isna().all()
    assert (p.expected_shortfall_usd[ok] >= 0).all() and ((p.risk_probability > 0) & (p.risk_probability < 1)).all()
    assert (p.forecast_revenue_usd >= 0).all() and (p.forecast_low_80_usd <= p.forecast_high_80_usd).all()
    done = p.realized_revenue_usd.notna()
    assert np.allclose(p.realized_shortfall_usd[done & ok], np.maximum(p.target_usd[done & ok] - p.realized_revenue_usd[done & ok], 0))
    inf = p[p.evaluation_role.str.startswith("inference")]
    assert len(inf) == 20 and inf.realized_revenue_usd.isna().all() and inf.realized_miss.isna().all()
    assert p.prediction_id.is_unique and p.prediction_id.str.startswith("pred_").all()


def test_report_has_chronological_splits_baselines_and_no_accuracy_only_claims(dev_models_root):
    _, r = dev_models_root
    rk = r["reports"]["risk"]
    assert {s: rk["splits"][s]["origins"] for s in ("train", "validation", "test")} == {"train": 19, "validation": 10, "test": 8}
    for split in ("validation", "test"):
        m = rk["split_metrics"][split]
        assert set(m) >= {"majority", "prevalence", "rule_seasonal_naive", "rule_trailing_attainment", "logistic", "xgboost"}
        for k in ("pr_auc", "roc_auc", "precision", "recall", "brier", "precision_at_10", "prevalence", "n"):
            assert k in m["logistic"] and "accuracy" not in m["logistic"]
        assert m["majority"]["pr_auc"] == pytest.approx(m["majority"]["prevalence"])     # constant score: AP equals prevalence
    assert len(rk["calibration"]["logistic"]) == 10 and rk["by_year"] and rk["by_segment"]
    fr = r["reports"]["forecast"]
    for split in ("validation", "test"):
        assert set(fr["split_metrics"][split]) == {"seasonal_naive", "trailing_3m", "trailing_12m_quarter", "xgboost"}
        assert {"wape", "mae_usd", "bias"} <= set(fr["split_metrics"][split]["xgboost"])
    assert 0.0 <= fr["interval_80"]["test_coverage"] <= 1.0
    assert rk["chosen_family"] in ("logistic", "xgboost") and fr["chosen_system"] in ("xgboost", "seasonal_naive")


@pytest.mark.parametrize("kind", ["logistic", "xgboost"])
def test_attributions_add_up_to_the_model_margin(kind, dev_models_root):
    root, r = dev_models_root
    from models import data
    t, info = data.load_tables(root)
    panel = features.build_panel(t, pd.date_range(features.FIRST_ORIGIN, info["as_of_date"], freq="ME"), info["as_of_date"])
    sp = risk.labelled(panel)
    pre, clf = risk.fit_logistic(sp["train"], 1.0) if kind == "logistic" else risk.fit_xgb(sp["train"], sp["validation"], 2, 1)
    a = explain.attributions(kind, pre, clf, sp["test"], sp["train"])
    assert explain.additivity_error(a) < 1e-4
    g = explain.by_feature(a)
    assert np.abs(a["base"] + g.sum(axis=1).to_numpy() - a["margin"]).max() < 1e-4   # grouping keeps additivity
    again = explain.attributions(kind, pre, clf, sp["test"], sp["train"])
    assert np.allclose(a["values"], again["values"])                                  # deterministic for a fixed seed


def test_no_label_column_is_a_feature_and_published_risk_additivity_is_recorded(dev_models_root):
    _, r = dev_models_root
    assert not [c for c in features.FEATURE_COLUMNS if c.startswith(LABEL_PREFIXES)]
    assert r["shap_additivity_max_abs_error"] < 1e-4


def test_features_are_truncation_invariant_on_generated_data(dev_models_root):
    from models import data
    from validation import leakage
    root, _ = dev_models_root
    t, _ = data.load_tables(root)
    r = leakage.check_truncation_invariance(features.build_features, t, ["2023-03-31", "2024-12-31", "2025-09-30", "2026-07-31"], ["dealer_id"])
    assert r.status == "pass", r.sample
    # and the check has teeth on this data: a builder that peeks at the whole retail table is caught
    def leaky(tables, as_of):
        f = features.build_features(tables, as_of)
        f["rev_3m"] = f.dealer_id.map(tables["retail_sale"].groupby("dealer_id").retail_usd.sum())
        return f
    assert leakage.check_truncation_invariance(leaky, t, ["2024-12-31"], ["dealer_id"]).status == "fail"


def test_by_year_and_segment_rows_keep_the_actual_prevalence(dev_models_root):
    # regression: the baseline system named "prevalence" used to overwrite the row's own prevalence field
    _, r = dev_models_root
    rk = r["reports"]["risk"]
    for row in rk["by_year"] + rk["by_segment"]:
        assert isinstance(row["actual_prevalence"], float) and 0.0 <= row["actual_prevalence"] <= 1.0
        assert "prevalence" not in row or isinstance(row["prevalence"], dict)   # a baseline system's metrics, never the data rate
    t = {x["role"]: x for x in rk["by_year"]}
    assert abs(sum(x["actual_prevalence"] * x["rows"] for x in rk["by_year"] if x["role"] == "test")
               / sum(x["rows"] for x in rk["by_year"] if x["role"] == "test") - rk["splits"]["test"]["prevalence"]) < 1e-9


def test_pipeline_version_is_part_of_the_model_id():
    a = train.model_id("risk", "logistic", "syn-x-aaaa", {"hyper": 1})
    assert a == train.model_id("risk", "logistic", "syn-x-aaaa", {"hyper": 1}) and train.PIPELINE_VERSION in train.ID_SPEC_NOTE


def test_holdout_scores_a_published_model_on_another_build_without_refitting(dev_models_root):
    from models import holdout
    root, r = dev_models_root
    out = holdout.run(root, r["risk_model_id"], r["forecast_model_id"], root)   # same build: must reproduce the test numbers
    t = r["reports"]["risk"]["split_metrics"]["test"][r["reports"]["risk"]["chosen_family"]]
    assert out["rows"] == t["n"] and out["risk"]["pr_auc"] == pytest.approx(t["pr_auc"], abs=1e-9)
    assert out["forecast"]["wape"] == pytest.approx(r["reports"]["forecast"]["split_metrics"]["test"][r["reports"]["forecast"]["chosen_system"]]["wape"], abs=1e-9)
