"""Opportunity services over a hand-made bundle on the dev snapshot."""
import json
import hashlib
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
    card = {"model_id": "opportunity-test", "data_build_id": a["data_build_id"],
            "compatible_data_build_ids": [a["data_build_id"]], "as_of": "2026-10-31",
            "assumptions": {"scenario": {"price_elasticity": -1, "rate_elasticity_per_point": -0.1,
                                         "max_price_change_pct": 15, "max_rate_change_points": 3}}}
    (d / "card.json").write_text(json.dumps(card))
    pd.DataFrame({"unit_id": ["u1", "u2"], "from_dealer_id": ["D001", "D002"], "to_dealer_id": ["D002", "D003"], "product_family": "combine",
                  "days_in_stock": [200, 300], "miles_assumed": 120.0, "transport_usd": 300.0, "expected_benefit_usd": [1.0, 2.0]}).to_parquet(d / "trades.parquet")
    pd.DataFrame({"dealer_id": ["D001"], "territory_id": ["T1"], "product_family": ["combine"], "forecast_units": [2.0], "price_usd": [1000.0],
                  "cost_usd": [800.0], "finance_share": [0.0], "rate_pct": [5.0], "term_months": [48.0], "down_usd": [0.0]}).to_parquet(d / "scenario_base.parquet")
    protected = [p for p in d.iterdir() if p.is_file()]
    integrity = {"model_id": card["model_id"], "data_build_id": card["data_build_id"],
                 "compatible_data_build_ids": card["compatible_data_build_ids"],
                 "artifacts": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in protected}}
    (d / "INTEGRITY_MANIFEST.json").write_text(json.dumps(integrity))
    protected = [p for p in d.iterdir() if p.is_file() and p.name not in ("SHA256SUMS",)]
    (d / "SHA256SUMS").write_text("".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n"
                                           for p in sorted(protected)))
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
