"""Generator 1a.5 behaviour: replacement, purchase cycle, PTx, utilisation, service, supply allocation.

Each test checks a direction the simulator is designed to have, on dev scale. None of them is tuned to a model metric.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from pipelines.synthetic import generate as G

ROOT = Path(__file__).resolve().parents[2]
DEV = json.loads((ROOT / "config/generation/dev.json").read_text())
Y = lambda d: 2000 + d / 365.25  # noqa: E731  (only differences matter)


@pytest.fixture(scope="module")
def T():
    return G.build(DEV)


def test_service_visit_rate_rises_with_unit_age(T):
    own, eu, sv = T["fleet_ownership"], T["equipment_unit"], T["service_record"]
    o = own.join(eu.manufactured_on, on="unit_id")
    lo, hi = np.maximum(o.start_date, G.day(DEV["start_date"])), o.end_date.fillna(G.day(DEV["end_date"])).clip(upper=G.day(DEV["end_date"]))
    o = o.assign(years=(hi - lo).clip(lower=0) / 365.25, mid=((lo + hi) / 2 - o.manufactured_on) / 365.25)
    o["visits"] = o.unit_id.map(sv.groupby("unit_id").size()).fillna(0)
    o = o[o.years > 0.3]
    young = o[o.mid < 3]
    old = o[o.mid > 9]
    assert old.visits.sum() / old.years.sum() > 1.5 * young.visits.sum() / young.years.sum()


def test_repair_share_rises_with_age(T):
    sv, eu = T["service_record"], T["equipment_unit"]
    s = sv.join(eu.manufactured_on, on="unit_id")
    age = (s.service_date - s.manufactured_on) / 365.25
    assert (s[age > 9].service_type == "repair").mean() > (s[age < 2].service_type == "repair").mean() + 0.2


def test_engine_hours_vary_year_to_year_within_a_unit_and_never_decrease(T):
    sv = T["service_record"].dropna(subset=["engine_hours"]).sort_values(["unit_id", "service_date"])
    assert (sv.groupby("unit_id").engine_hours.diff().dropna() >= 0).all()
    eu = T["equipment_unit"]
    s = sv.join(eu.manufactured_on, on="unit_id")
    s = s.assign(age=(s.service_date - s.manufactured_on) / 365.25)
    s = s[s.age > 0.25].assign(hpy=lambda x: x.engine_hours.astype(float) / x.age)
    g = s.groupby("unit_id").hpy.agg(["std", "mean", "count"])
    g = g[g["count"] > 2]
    assert (g["std"] / g["mean"]).mean() > 0.03          # 1a.4 had 0.0003: every unit ran at one fixed rate


def test_trade_ins_are_old_units_not_new_ones(T):
    own, eu = T["fleet_ownership"], T["equipment_unit"]
    ended = own[own.end_date.notna()].join(eu.manufactured_on, on="unit_id")
    age = (ended.end_date - ended.manufactured_on) / 365.25
    assert len(ended) > 500 and (age < 1).mean() < 0.03 and age.median() > 6   # 1a.4: 9% under one year


def test_ptx_uptake_depends_on_farm_size_and_is_not_one_per_unit(T):
    cu, up, own = T["customer"], T["upgrade_purchase"], T["fleet_ownership"]
    q = pd.qcut(cu.acres, 4, labels=False, duplicates="drop")
    units = own.groupby("customer_id").size().reindex(cu.index).fillna(0)
    ups = up.groupby("customer_id").size().reindex(cu.index).fillna(0)
    rate = [ups[q == k].sum() / units[q == k].sum() for k in sorted(q.unique())]
    assert rate[-1] > 1.5 * rate[0]                      # per owned unit, not only more units per farm
    assert (up.groupby("unit_id").size() > 1).any()


def test_recent_buyers_rarely_buy_again_so_same_family_repeats_are_spread_out(T):
    rs, eu, pr = T["retail_sale"], T["equipment_unit"], T["product"]
    r = rs.assign(fam=rs.unit_id.map(eu.product_id).map(pr.product_family)).sort_values(["customer_id", "fam", "sale_date"])
    gap = r.groupby(["customer_id", "fam"]).sale_date.diff().dropna()
    assert gap.median() > 120


def test_each_stochastic_process_keeps_its_own_draw():
    """A customer's churn, buying frailty and PTx draws come from different streams: changing one config knob that only
    touches the behavior stream must leave the customer table byte-identical."""
    a = G.build(DEV)
    b = G.build(dict(DEV, purchase_frailty_shape=3.0))
    pd.testing.assert_frame_equal(a["customer"], b["customer"])
    assert not a["retail_sale"].equals(b["retail_sale"])


def test_supply_allocation_cut_lowers_wholesale_and_later_retail():
    base = G.build(DEV)
    cut = G.build(dict(DEV, supply_fill_rate_by_year={**DEV["supply_fill_rate_by_year"], "2025": 0.6}))
    yr = lambda t, col, y: int(((G_year(t, col)) == y).sum())  # noqa: E731
    w = lambda t: ((t["wholesale_shipment"].received_on >= G.day(DEV["start_date"])) & (G_year(t["wholesale_shipment"], "received_on") == 2025)).sum()
    assert w(cut) < 0.95 * w(base)                       # 1a.4: the same cut moved units by 0.2%
    r = lambda t, y: int((G_year(t["retail_sale"], "sale_date") == y).sum())
    assert r(cut, 2025) + r(cut, 2026) < r(base, 2025) + r(base, 2026)


def G_year(df, col):
    return pd.to_datetime(df[col], unit="D", origin="1970-01-01").dt.year
