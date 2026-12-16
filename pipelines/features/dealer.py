"""Schema v2 dealer features at a month-end origin (point in time). SYNTHETIC data.

Visibility rules (docs/ml/FEATURES.md):
- close estimates: the latest revision with effective_date <= origin;
- pipeline product: never `product_id` (the product finally sold); only quoted value and, elsewhere, quoted_product_id;
- financing offers: effective_on <= origin; `status` is final-state and is never read;
- dealer orders: `quantity` at order_date; `filled_quantity` only when the last fill (`filled_on`) is <= origin; `status` never read;
- allocation windows: plans with planned_on <= origin; costs: latest effective_date <= origin.
"""
import numpy as np
import pandas as pd

V2_COLUMNS = [
    "activity_90d", "demo_90d", "pipe_due_value_usd", "pipe_due_count", "pipe_overdue_share",
    "fin_offers_90d", "fin_offer_rate_90d", "fin_share_12m",
    "alloc_next3m_units", "alloc_over_units_3m", "unfilled_order_units_180d", "gross_margin_12m",
]


def open_opportunities(t: dict, a: pd.Timestamp) -> pd.DataFrame:
    """Opportunities open at `a` with the close estimate in force then. Index: opportunity_id."""
    ev = t["crm_stage_event"]
    closed = ev.opportunity_id[(ev.event_date <= a) & ev.stage.isin(["won", "lost"])]
    opp = t["crm_opportunity"]
    o = opp[(opp.created_on <= a) & ~opp.opportunity_id.isin(closed)].copy()
    if "quoted_product_id" in o.columns and "launched_on" in t["product"].columns:
        launch = t["product"].set_index("product_id").launched_on
        o = o[(pd.to_datetime(o.quoted_product_id.map(launch)).notna()) &
              (pd.to_datetime(o.quoted_product_id.map(launch)) <= a)]
    o = o.set_index("opportunity_id")
    ce = t["crm_close_estimate"]
    ce = ce[ce.effective_date <= a].sort_values("effective_date", kind="stable").drop_duplicates("opportunity_id", keep="last")
    return o.assign(expected_close_on=ce.set_index("opportunity_id").expected_close_on.reindex(o.index))


def dealer_extras(t: dict, a: pd.Timestamp, idx: pd.Index, units_3m: pd.Series) -> pd.DataFrame:
    """V2_COLUMNS for dealers `idx`; all missing when the build has no v2 tables (v1 snapshots stay usable)."""
    f = pd.DataFrame(np.nan, index=idx, columns=V2_COLUMNS)
    if "crm_close_estimate" not in t:
        return f
    z = lambda s: s.reindex(idx).fillna(0.0)  # noqa: E731
    d90, d180, y1 = a - pd.Timedelta(days=90), a - pd.Timedelta(days=180), a - pd.DateOffset(months=12)
    w_end = a + pd.offsets.MonthEnd(3)
    act = t["crm_activity"]
    act = act[(act.activity_date > d90) & (act.activity_date <= a)]
    f["activity_90d"] = z(act.groupby("dealer_id").size())
    f["demo_90d"] = z(act[act.activity_type == "demo"].groupby("dealer_id").size())
    o = open_opportunities(t, a)
    due = o[(o.expected_close_on > a) & (o.expected_close_on <= w_end)]
    f["pipe_due_value_usd"] = z(due.groupby("dealer_id").quoted_value_usd.sum())
    f["pipe_due_count"] = z(due.groupby("dealer_id").size())
    dated = o[o.expected_close_on.notna()]
    f["pipe_overdue_share"] = (dated.expected_close_on <= a).groupby(dated.dealer_id).mean().reindex(idx)
    fo = t["financing_offer"]
    fo = fo[(fo.effective_on > d90) & (fo.effective_on <= a)]
    f["fin_offers_90d"] = z(fo.groupby("dealer_id").size())
    f["fin_offer_rate_90d"] = fo.groupby("dealer_id").annual_rate_pct.mean().reindex(idx)
    rs = t["retail_sale"]
    rs = rs[(rs.sale_date > y1) & (rs.sale_date <= a)]
    f["fin_share_12m"] = rs.groupby("dealer_id").finance_flag.mean().reindex(idx)
    aw = t["allocation_window"]
    aw = aw[(aw.planned_on <= a) & (aw.window_end > a) & (aw.window_start <= w_end)]
    overlap = (aw.window_end.clip(upper=w_end) - aw.window_start.clip(lower=a + pd.Timedelta(days=1))).dt.days + 1
    share = overlap / ((aw.window_end - aw.window_start).dt.days + 1)
    f["alloc_next3m_units"] = z((aw.planned_units * share).groupby(aw.dealer_id).sum())
    f["alloc_over_units_3m"] = (f.alloc_next3m_units / units_3m.reindex(idx).where(lambda s: s > 0)).astype(float)
    od = t["dealer_order"]
    od = od[(od.order_date > d180) & (od.order_date <= a)]
    got = od.filled_quantity.where(od.filled_on <= a, 0)
    f["unfilled_order_units_180d"] = z((od.quantity - got).groupby(od.dealer_id).sum())
    sold = rs[["dealer_id", "unit_id", "sale_date", "retail_usd"]].merge(t["equipment_unit"][["unit_id", "product_id"]], on="unit_id")
    cost = t["product_cost"][["product_id", "effective_date", "dealer_cost_usd"]].sort_values("effective_date")
    sold = pd.merge_asof(sold.sort_values("sale_date"), cost, left_on="sale_date", right_on="effective_date", by="product_id")
    g = sold[sold.dealer_cost_usd.notna()].groupby("dealer_id")[["retail_usd", "dealer_cost_usd"]].sum()
    f["gross_margin_12m"] = ((g.retail_usd - g.dealer_cost_usd) / g.retail_usd).reindex(idx)
    return f.astype(float)
