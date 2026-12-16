"""Anomaly, trade, allocation and scenario rules on small hand-made inputs, and truncation invariance of the customer rows."""
import numpy as np
import pandas as pd
import pytest

from models import data, operations as ops
from pipelines.features import customer as C
from validation.leakage import check_truncation_invariance


def test_lead_spike_is_found_and_the_market_wide_surge_is_not():
    rows = []
    for k, m in enumerate(pd.period_range("2023-01", "2024-03", freq="M")):
        for d in ["A", *[f"D{i:02d}" for i in range(19)]]:
            n = 10 * (3 if m == pd.Period("2024-01") else 1) * (4 if (d, str(m)) == ("A", "2024-03") else 1)
            rows += [{"dealer_id": d, "created_on": m.to_timestamp()}] * n
    f = ops.lead_anomalies(pd.DataFrame(rows), "2024-03-31")
    assert [(r.dealer_id, str(r.month), r.direction, str(r.demand_month)) for r in f.itertuples()] == [("A", "2024-03", "spike", "2024-05")]
    assert ops.score_anomalies([("A", pd.Period("2024-03"))], [("A", pd.Period("2024-05"))], 3)["recall"] == 1.0


def trade_inputs():
    stock = pd.DataFrame({"unit_id": ["u1", "u2", "u3"], "dealer_id": "A", "territory_id": "T1", "product_family": "combine", "brand": "x",
                          "days_in_stock": [400, 300, 10]})
    need = pd.DataFrame({"dealer_id": ["A", "B", "C"], "territory_id": "T1", "product_family": "combine", "forecast_units": [1.0, 1.0, 1.0]})
    value = pd.DataFrame({"unit_id": ["u1", "u2", "u3"], "dealer_cost_usd": 100_000.0, "margin_usd": 20_000.0})
    assume = {"aged_days": 180, "miles_same_territory": 100, "miles_cross_territory": 500, "carrying_rate_annual": 0.08}
    return stock, need, value, assume, {"A": 2.0}


def test_trades_respect_brand_surplus_and_receiver_need():
    stock, need, value, assume, rate = trade_inputs()
    brands = {("B", "x")}                                        # C does not carry the brand
    t = ops.trade_candidates(stock, need, brands, value, assume, rate)
    assert t[["unit_id", "to_dealer_id"]].values.tolist() == [["u1", "B"]]     # one slot, the oldest of the aged units
    assert t.transport_usd.iloc[0] == 200.0
    checks = ops.check_trades(t, stock, need, brands)
    assert checks.pop("moves") == 1 and set(checks.values()) == {0}


def test_scenario_arithmetic_and_range():
    base = pd.DataFrame({"product_family": ["combine"], "forecast_units": [10.0], "price_usd": [100_000.0], "cost_usd": [80_000.0],
                         "finance_share": [0.5], "rate_pct": [0.0], "term_months": [50.0], "down_usd": [0.0]})
    a = {"price_elasticity": -1.0, "rate_elasticity_per_point": -0.1, "max_price_change_pct": 15, "max_rate_change_points": 3}
    r = ops.scenario(base, -10, 0, a).iloc[0]
    assert r.scenario_units == pytest.approx(11.0) and r.scenario_revenue_usd == pytest.approx(990_000) and r.scenario_monthly_payment_usd == pytest.approx(1800)
    assert ops.scenario(base, 0, 2, a).iloc[0].scenario_units == pytest.approx(9.0)    # 1 + 0.5 x -0.1 x 2
    with pytest.raises(ValueError):
        ops.scenario(base, -30, 0, a)


def test_allocation_flags():
    stock = pd.DataFrame({"dealer_id": ["B"] * 6, "product_family": "combine"})
    need = pd.DataFrame({"dealer_id": ["A", "B"], "territory_id": "T1", "product_family": "combine", "forecast_units": [3.0, 2.0]})
    planned = pd.DataFrame({"dealer_id": ["A"], "product_family": ["combine"], "planned_units": [1.0]})
    assert ops.allocation_review(stock, need, planned).flag.tolist() == ["short", "surplus"]


@pytest.mark.parametrize("fn,keys", [(C.replacement_rows, ["customer_id", "product_family"]), (C.aftermarket_rows, ["customer_id"]),
                                     (C.ptx_rows, ["unit_id", "upgrade_product_id"]), (C.conversion_rows, ["opportunity_id"])])
def test_customer_rows_do_not_change_when_the_future_is_removed(dev_models_root, fn, keys):
    tables = data.load_tables(dev_models_root[0])[0]
    r = check_truncation_invariance(fn, tables, ["2023-12-31", "2025-06-30"], keys)
    assert r.status == "pass", r


def test_winback_features_do_not_change_when_the_future_is_removed(dev_models_root):
    from models.study.tasks import winback_panel
    tables = data.load_tables(dev_models_root[0])[0]
    a = "2025-06-30"
    def at(t, as_of):
        p = winback_panel(t, "2026-10-31")
        return p[p.as_of == pd.Timestamp(as_of)].drop(columns=["y", "split"]).reset_index(drop=True)
    r = check_truncation_invariance(at, tables, [a], ["customer_id"])
    assert r.status == "pass", r
