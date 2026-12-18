"""Generator 2.0: schema v2 tables are populated and respect point-in-time rules (docs/data/DATA_SCHEMA_V2.md)."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from pipelines.synthetic import generate as G

ROOT = Path(__file__).resolve().parents[2]
DEV = json.loads((ROOT / "config/generation/dev.json").read_text())
END = G.day(DEV["end_date"])
V2 = ("crm_activity", "crm_close_estimate", "financing_offer", "product_cost", "dealer_cost_assumption", "allocation_window", "dealer_order")


@pytest.fixture(scope="module")
def T():
    return G.build(DEV)


def test_every_v2_table_is_populated(T):
    for name in V2:
        assert len(T[name]) > 100, name
    assert "quoted_product_id" in T["crm_opportunity"] and "launched_on" in T["product"]
    assert {"finance_offer_id", "finance_rate_pct", "finance_term_months", "finance_down_payment_usd", "finance_effective_on"} <= set(T["retail_sale"])


def test_product_substitution_is_a_difference_not_a_rewrite(T):
    o = T["crm_opportunity"]
    assert 0 < (o.quoted_product_id != o.product_id).mean() < 0.5
    won = set(T["crm_stage_event"].query("stage == 'won'").opportunity_id)
    lost_or_open = o[~o.index.isin(won)]
    assert (lost_or_open.quoted_product_id == lost_or_open.product_id).all()   # only a purchase changes the product


def test_close_estimates_use_only_information_available_then(T):
    ce, ev, o = T["crm_close_estimate"], T["crm_stage_event"], T["crm_opportunity"]
    term = ev[ev.stage.isin(["won", "lost"])].groupby("opportunity_id").event_date.min()
    ce = ce.join(term.rename("closed"), on="opportunity_id")
    assert (ce.effective_date >= o.created_on.to_numpy()[ce.opportunity_id]).all()
    assert (ce.closed.isna() | (ce.effective_date < ce.closed)).all()          # no revision on or after the close
    assert (ce.expected_close_on.isna() | (ce.expected_close_on >= ce.effective_date)).all()
    assert ce.groupby("opportunity_id").size().max() > 1                       # revisions exist
    assert not ce.duplicated(["opportunity_id", "effective_date"]).any()


def test_activity_stays_inside_the_opportunity_lifetime(T):
    a, ev, o = T["crm_activity"], T["crm_stage_event"], T["crm_opportunity"]
    a = a[a.opportunity_id.notna()]
    last = ev.groupby("opportunity_id").event_date.max()
    oid = a.opportunity_id.astype(int)
    assert (a.activity_date >= o.created_on.to_numpy()[oid]).all()
    assert (a.activity_date <= last.reindex(oid).fillna(END).to_numpy()).all()
    assert set(T["crm_activity"].activity_type) == {"visit", "call", "demo", "campaign", "service_contact"}
    s = T["crm_activity"]
    assert s[s.outcome_status != "available"].outcome.isna().all() and s[s.outcome_status == "available"].outcome.notna().all()


def test_financing_offers_precede_sales_and_cash_sales_have_no_terms(T):
    rs, fo = T["retail_sale"], T["financing_offer"]
    f = rs[rs.finance_flag]
    assert f.finance_offer_id.notna().all() and rs[~rs.finance_flag].finance_offer_id.isna().all()
    off = fo.loc[f.finance_offer_id.astype(int)]
    assert (off.effective_on.to_numpy() <= f.sale_date.to_numpy()).all()
    assert (off.annual_rate_pct.to_numpy() == f.finance_rate_pct.to_numpy()).all()
    assert (off.status == "accepted").sum() == len(f) and (fo.status != "accepted").sum() > 0


def test_financing_rate_follows_the_policy_rate(T):
    fo, mc = T["financing_offer"], T["synthetic_macro_scenario"]
    a = fo[fo.status == "accepted"].copy()
    a["month"] = G.months_of(a.effective_on.to_numpy())[0]          # dev-scale frames carry month ordinals and integer days
    pol = mc[mc.series_id == "synthetic_interest_rate_pct"][["month", "value"]]
    a = a.merge(pol, on="month")
    assert len(a) > 100 and np.corrcoef(a.annual_rate_pct, a.value)[0, 1] > 0.5   # offers are priced off the policy rate plus a spread
    assert a.annual_rate_pct.between(0.9, 14).all() and a.term_months.isin([36, 48, 60, 72]).all()


def test_costs_are_effective_dated_and_manufacturer_cost_is_below_dealer_cost(T):
    pc = T["product_cost"]
    assert (pc.manufacturer_cost_usd < pc.dealer_cost_usd).all()
    assert set(T["dealer_cost_assumption"].cost_kind) == {"transport_per_mile", "incentive_budget", "fixed_operating_cost"}
    assert pc.groupby("product_id").effective_date.nunique().max() > 1          # a cost history, not a single point


def test_products_launched_in_history_are_not_sold_or_quoted_before_launch(T):
    p = T["product"]
    new = p[p.launched_on > G.day(DEV["start_date"])]
    assert len(new) == DEV["new_product_launches"]
    eu, ws, o = T["equipment_unit"], T["wholesale_shipment"], T["crm_opportunity"]
    ship = ws.join(eu.product_id, on="unit_id")
    assert (ship.shipped_on >= p.launched_on.to_numpy()[ship.product_id]).all()
    assert (o.created_on >= p.launched_on.to_numpy()[o.quoted_product_id]).all()
    assert p.launched_on.notna().all()


def test_orders_agree_with_fulfilment_and_allocation_is_a_plan(T):
    do, aw = T["dealer_order"], T["allocation_window"]
    assert (do.filled_quantity + do.cancelled_quantity <= do.quantity).all()
    assert ((do.status == "filled") == (do.filled_quantity == do.quantity)).all()
    assert (do.filled_on.isna() == (do.filled_quantity == 0)).all()
    assert (aw.planned_on <= aw.window_start).all() and (aw.window_end >= aw.window_start).all()
    assert do.filled_quantity.sum() <= len(T["wholesale_shipment"])
    assert (do.status == "submitted").sum() > 0 and (do.status == "cancelled").sum() > 0


def test_v2_streams_do_not_move_core_draws():
    cfg = dict(DEV, new_product_launches=0)
    a, b = G.build(cfg), G.build(dict(cfg, close_estimate_max_slips=1, activity_base_per_opportunity=2.0, campaigns_per_customer_year=2.0))
    for name in ("retail_sale", "crm_opportunity", "wholesale_shipment", "service_record"):
        pd.testing.assert_frame_equal(a[name][[c for c in a[name].columns if not c.startswith("finance_")]], b[name][[c for c in b[name].columns if not c.startswith("finance_")]])
