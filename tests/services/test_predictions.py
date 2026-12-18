"""C4 prediction functions: predict_dealer_risk, explain_prediction, rank_risks."""
from datetime import date

import pytest

from contracts.models import Scope
from services import metrics
from services.metrics import explain_prediction, predict_dealer_risk, rank_risks
from tests.services import fixture_snapshot


def sc(**kw):
    return Scope(as_of_date=kw.pop("as_of_date", date(2026, 10, 31)), **kw)


def test_predict_dealer_risk_at_the_inference_origin(dev_models_root):
    root, r = dev_models_root
    res = predict_dealer_risk(sc(), root=root)
    assert res.data_build_id == r["data_build_id"] and len(res.rows) == 20 and res.error is None
    row = res.rows[0]
    for k in ("dealer_id", "risk_probability", "forecast_revenue_usd", "target_usd", "projected_shortfall_usd",
              "expected_shortfall_usd", "realized_revenue_usd", "realized_shortfall_usd", "evaluation_role", "prediction_id"):
        assert k in row
    assert row["realized_revenue_usd"] is None and row["realized_shortfall_usd"] is None     # outcome not yet observed
    assert all(0 < x["risk_probability"] < 1 for x in res.rows)
    classes = {(e.metric, e.evidence_class, e.model_id) for e in res.evidence}
    assert ("risk_probability", "prediction", r["risk_model_id"]) in classes
    assert ("projected_shortfall_usd", "prediction", r["forecast_model_id"]) in classes
    assert all(e.source_kind == "synthetic" for e in res.evidence)
    assert predict_dealer_risk(sc(), root=root).evidence[0].evidence_id == res.evidence[0].evidence_id


def test_backtest_origin_shows_realized_losses_apart_from_forecasts(dev_models_root):
    root, _ = dev_models_root
    res = predict_dealer_risk(sc(as_of_date=date(2026, 5, 31)), root=root)
    done = [x for x in res.rows if x["realized_revenue_usd"] is not None]
    assert done and all(x["evaluation_role"] == "test" for x in res.rows)
    x = done[0]
    assert x["forecast_revenue_usd"] != x["realized_revenue_usd"]
    assert any("realized" in e.metric for e in res.evidence if e.evidence_class == "observation")
    early = predict_dealer_risk(sc(as_of_date=date(2023, 6, 30)), root=root)
    assert any("in-sample" in w for w in early.warnings)


def test_scope_filters_and_errors(dev_models_root):
    root, _ = dev_models_root
    one = predict_dealer_risk(sc(dealer_id="D0003"), root=root)
    assert [x["dealer_id"] for x in one.rows] == ["D0003"]
    for bad in (dict(as_of_date=date(2026, 10, 15)), dict(as_of_date=date(2022, 12, 31)), dict(product_family="combine"),
                dict(hp_band="300+"), dict(dealer_id="D9999")):
        with pytest.raises(metrics.ScopeError):
            predict_dealer_risk(sc(**bad), root=root)


def test_models_not_published_is_an_explicit_error(tmp_path):
    root = fixture_snapshot.make(tmp_path)
    with pytest.raises(metrics.ModelUnavailable):
        predict_dealer_risk(sc(), root=root)


def test_rank_risks_orders_by_provisional_expected_shortfall_and_shows_probability_beside_it(dev_models_root):
    root, _ = dev_models_root
    res = rank_risks(sc(), limit=5, root=root)
    assert len(res.rows) == 5 and [x["rank"] for x in res.rows] == [1, 2, 3, 4, 5]
    s = [x["expected_shortfall_usd"] for x in res.rows]
    assert s == sorted(s, reverse=True) and all(x["risk_probability"] is not None for x in res.rows)
    full = rank_risks(sc(), limit=100, root=root)
    assert all(x["projected_shortfall_usd"] is not None for x in full.rows)
    assert any("probability" in w and "not multiplied" in w for w in res.warnings)
    with pytest.raises(ValueError):
        rank_risks(sc(), limit=0, root=root)


def test_explain_prediction_adds_up_and_is_labelled_non_causal(dev_models_root):
    root, _ = dev_models_root
    top = rank_risks(sc(), limit=1, root=root).rows[0]
    res = explain_prediction(top["prediction_id"], root=root)
    contrib = [x for x in res.rows if x["feature"] not in ("(base value)", "(margin)")]
    base = next(x for x in res.rows if x["feature"] == "(base value)")["contribution_logodds"]
    margin = next(x for x in res.rows if x["feature"] == "(margin)")["contribution_logodds"]
    assert base + sum(x["contribution_logodds"] for x in contrib) == pytest.approx(margin, abs=1e-4)
    top5 = [x for x in contrib if x["feature"] != "(all other features)"]
    assert len(top5) == 5 and [abs(x["contribution_logodds"]) for x in top5] == sorted((abs(x["contribution_logodds"]) for x in top5), reverse=True)
    assert any("not causal" in w for w in res.warnings) and any("ranking" in w for w in res.warnings)
    assert all(e.evidence_class == "attribution" and e.model_id for e in res.evidence)
    with pytest.raises(metrics.ScopeError):
        explain_prediction("pred_doesnotexist", root=root)
