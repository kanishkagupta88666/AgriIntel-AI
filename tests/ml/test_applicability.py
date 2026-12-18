"""Statuses, actions and their effect on served predictions."""
import json

import numpy as np
import pandas as pd
import pytest

from models import applicability as A


def frames(n=400):
    rng = np.random.default_rng(0)
    x = pd.DataFrame({"count": rng.integers(0, 10, n).astype(float), "yoy_3m": rng.normal(0, 0.2, n), "conv_12m": rng.random(n), "size": rng.choice(["S", "L"], n)})
    return x, A.fit_reference(x, x, ["count", "yoy_3m", "conv_12m"], ["size"])


@pytest.mark.parametrize("change,status", [
    ({}, "ok"), ({"count": 9.6}, "drift"), ({"count": 500.0}, "material_ood"), ({"count": -1.0}, "domain_violation"),
    ({"conv_12m": 1.4}, "domain_violation"), ({"count": np.nan}, "missing_required"), ({"count": np.inf}, "invalid_input"),
    ({"count": "many"}, "invalid_input"), ({"size": "XL"}, "unseen_category"), ({"yoy_3m": -3.0}, "material_ood")])
def test_each_status(change, status):
    _, ref = frames()
    row = pd.DataFrame([{"count": 5.0, "yoy_3m": 0.0, "conv_12m": 0.5, "size": "S"} | change])
    assert A.assess(row, ref).applicability.iloc[0] == status


def test_just_beyond_the_training_maximum_is_not_a_rejection():
    x, ref = frames()
    row = x.head(1).assign(count=x["count"].max() + 1)
    out = A.apply("aftermarket", row, ref)
    assert out.applicability.iloc[0] == "drift" and out.action.iloc[0] == "none"


def test_actions_follow_the_intended_use():
    assert A.action("aftermarket", "material_ood") == "warn" and A.action("winback", "material_ood") == "withhold"
    assert A.action("risk", "missing_required") == "withhold" and A.action("revenue", "domain_violation") == "fallback"
    assert A.action("revenue", "material_ood") == "warn" and A.action("demand", "unseen_category") == "fallback"


def test_withheld_probability_and_fallback_forecast_reach_the_served_rows(tmp_path):
    from services.predictions import applicability_warnings, applicable
    p = pd.DataFrame({"prediction_id": ["a", "b"], "dealer_id": ["D1", "D2"], "risk_probability": [0.8, 0.7], "forecast_revenue_usd": [100.0, 200.0],
                      "forecast_low_80_usd": [90.0, 180.0], "forecast_high_80_usd": [110.0, 220.0], "expected_shortfall_usd": [50.0, 60.0],
                      "projected_shortfall_usd": [40.0, 30.0], "target_usd": [140.0, 230.0]})
    folder = tmp_path / "models" / "applicability-x"
    folder.mkdir(parents=True)
    a = {"data_build_id": "b1", "applicability_id": "applicability-x", "risk_model_id": "r", "forecast_model_id": "f"}
    (folder / "card.json").write_text(json.dumps({"data_build_id": "b1", "models": {"risk_model_id": "r", "forecast_model_id": "f"}}))
    status = {"prediction_id": ["b", "a"], "applicability": ["missing_required", "ok"], "applicability_reason": ["rev_1m", ""]}
    pd.DataFrame(status | {"action": ["withhold", "none"]}).to_parquet(folder / "risk.parquet")
    pd.DataFrame(status | {"action": ["fallback", "none"], "fallback_usd": [120.0, 1.0]}).to_parquet(folder / "revenue.parquet")
    out = applicable(p, a, tmp_path)
    assert out.risk_probability.iloc[0] == 0.8 and pd.isna(out.risk_probability.iloc[1])
    assert out.forecast_revenue_usd.tolist() == [100.0, 120.0] and out.projected_shortfall_usd.tolist() == [40.0, 110.0]
    assert pd.isna(out.expected_shortfall_usd.iloc[1]) and pd.isna(out.forecast_low_80_usd.iloc[1])
    assert any("withheld" in w for w in applicability_warnings(out))
