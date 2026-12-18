"""Opportunity services over a hand-made bundle on the dev snapshot."""
import json
import shutil
from datetime import date

import pandas as pd
import pytest

from contracts.models import Scope
from services import opportunities as O
from services.metrics import ModelUnavailable, ScopeError

AS_OF = Scope(as_of_date=date(2026, 10, 31))


@pytest.fixture()
def root(dev_models_root, tmp_path):
    src, _ = dev_models_root
    shutil.copytree(src / "gold", tmp_path / "gold")
    p = tmp_path / "gold" / "active.json"
    a = json.loads(p.read_text()) | {"opportunity_bundle_id": "opportunity-test"}
    p.write_text(json.dumps(a))
    d = tmp_path / "models" / "opportunity-test"
    d.mkdir(parents=True)
    (d / "card.json").write_text(json.dumps({"model_id": "opportunity-test", "data_build_id": a["data_build_id"], "as_of": "2026-10-31",
                                             "assumptions": {"scenario": {"price_elasticity": -1, "rate_elasticity_per_point": -0.1,
                                                                          "max_price_change_pct": 15, "max_rate_change_points": 3}}}))
    pd.DataFrame({"unit_id": ["u1", "u2"], "from_dealer_id": ["D001", "D002"], "to_dealer_id": ["D002", "D003"], "product_family": "combine",
                  "days_in_stock": [200, 300], "miles_assumed": 120.0, "transport_usd": 300.0, "expected_benefit_usd": [1.0, 2.0]}).to_parquet(d / "trades.parquet")
    pd.DataFrame({"dealer_id": ["D001"], "territory_id": ["T1"], "product_family": ["combine"], "forecast_units": [2.0], "price_usd": [1000.0],
                  "cost_usd": [800.0], "finance_share": [0.0], "rate_pct": [5.0], "term_months": [48.0], "down_usd": [0.0]}).to_parquet(d / "scenario_base.parquet")
    return tmp_path


def test_trades_are_ordered_filtered_and_labelled(root):
    r = O.find_trade_candidates(AS_OF, root=root)
    assert [x["unit_id"] for x in r.rows] == ["u2", "u1"] and {e.evidence_class for e in r.evidence} == {"hypothesis"}
    assert any("consent" in w for w in r.warnings)
    with pytest.raises(ScopeError):
        O.find_trade_candidates(Scope(as_of_date=date(2026, 9, 30)), root=root)


def test_scenario_is_labelled_as_assumption(root):
    r = O.simulate_scenario(AS_OF, -10, root=root)
    assert r.rows[0]["scenario_units"] == 2.2 and r.evidence[0].evidence_class == "scenario_estimate"


def test_no_bundle_fails_closed(dev_models_root):
    with pytest.raises(ModelUnavailable):
        O.find_trade_candidates(AS_OF, root=dev_models_root[0])


def test_scenario_rejects_invalid_values_before_estimation(root):
    for name, bound in (("price_change_pct", 15), ("rate_change_points", 3)):
        for value in (float("nan"), float("inf"), -float("inf"), None, "2", True, 1j, [], bound + .01, -bound - .01):
            with pytest.raises(ValueError, match=name):
                O.simulate_scenario(AS_OF, root=root, **{name: value})
    for price, rate in ((-15, -3), (15, 3), (0, 0), (1.25, -.5)):
        result = O.simulate_scenario(AS_OF, price, rate, root=root)
        assert result.rows[0]["scenario_units"] == round(2 * (1 - price / 100), 2)
        assert result.evidence[0].source_kind == "assumption"
