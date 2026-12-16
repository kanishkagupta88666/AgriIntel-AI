"""Point-in-time rows for replacement, parts/service, PTx and CRM-conversion ranking. SYNTHETIC data.

Every function takes (tables, origin) and reads only rows dated on or before the origin. Current ownership: start_date <= a
and (end_date null or > a). A product is visible only from its launch date. The pipeline product is always `quoted_product_id`. Labels live in models/opportunities.py.
"""
import numpy as np
import pandas as pd

from pipelines.features.dealer import open_opportunities

CUSTOMER = ["acres", "tenure_years", "units_owned", "service_12m", "labor_12m", "parts_net_12m", "parts_lines_12m", "days_since_parts",
            "days_since_purchase", "activity_90d", "open_opps", "upgrades_bought"]


def owned_units(t: dict, a: pd.Timestamp) -> pd.DataFrame:
    o = t["fleet_ownership"]
    o = o[(o.start_date <= a) & (o.end_date.isna() | (o.end_date > a))]
    o = o[["unit_id", "customer_id"]].merge(t["equipment_unit"][["unit_id", "product_id", "manufactured_on"]], on="unit_id")
    p = t["product"]
    # Some legacy fleet records name a product launched later (T-44). The unit is physically in the fleet, so it stays (count, age,
    # hours), but its product and family are unknown until launch: no family replacement row and no compatibility, so no PTx row.
    o = o.merge(p[p.launched_on <= a][["product_id", "product_family"]], on="product_id", how="left")
    o["product_id"] = o.product_id.where(o.product_family.notna())
    sv = t["service_record"]
    hours = sv[sv.service_date <= a].groupby("unit_id").engine_hours.max()
    return o.assign(age_years=(a - o.manufactured_on).dt.days / 365.25, engine_hours=o.unit_id.map(hours).astype(float))


def customer_frame(t: dict, a: pd.Timestamp, owned: pd.DataFrame) -> pd.DataFrame:
    c = t["customer"]
    c = c[c.registered_on <= a].set_index("customer_id")
    idx, y1 = c.index, a - pd.DateOffset(months=12)
    f = c[["acres", "crop_segment", "state"]].copy()
    f["tenure_years"] = (a - c.registered_on).dt.days / 365.25
    z = lambda s: s.reindex(idx).fillna(0)  # noqa: E731
    f["units_owned"] = z(owned.groupby("customer_id").size())
    sv = t["service_record"]
    sv = sv[(sv.service_date > y1) & (sv.service_date <= a)].groupby("customer_id")
    f["service_12m"], f["labor_12m"] = z(sv.size()), z(sv.labor_usd.sum())
    pt = t["parts_transaction"]
    pt = pt[pt.transaction_date <= a]
    recent = pt[pt.transaction_date > y1].groupby("customer_id")
    f["parts_net_12m"], f["parts_lines_12m"] = z(recent.net_usd.sum()), z(recent.size())
    f["days_since_parts"] = (a - pt.groupby("customer_id").transaction_date.max().reindex(idx)).dt.days
    rs = t["retail_sale"]
    f["days_since_purchase"] = (a - rs[rs.sale_date <= a].groupby("customer_id").sale_date.max().reindex(idx)).dt.days
    act = t["crm_activity"]
    f["activity_90d"] = z(act[(act.activity_date > a - pd.Timedelta(days=90)) & (act.activity_date <= a)].groupby("customer_id").size())
    f["open_opps"] = z(open_opportunities(t, a).groupby("customer_id").size())
    up = t["upgrade_purchase"]
    f["upgrades_bought"] = z(up[up.purchase_date <= a].groupby("customer_id").size())
    return f


def aftermarket_rows(t: dict, a) -> pd.DataFrame:
    a = pd.Timestamp(a)
    owned = owned_units(t, a)
    f = customer_frame(t, a, owned)
    f = f[f.units_owned > 0].reset_index()
    f.insert(0, "as_of", a)
    return f


def replacement_rows(t: dict, a) -> pd.DataFrame:
    """One row per customer x owned family."""
    a = pd.Timestamp(a)
    owned = owned_units(t, a)
    f = customer_frame(t, a, owned)
    g = owned.groupby(["customer_id", "product_family"]).agg(family_units=("unit_id", "size"), oldest_age=("age_years", "max"),
                                                             newest_age=("age_years", "min"), max_hours=("engine_hours", "max")).reset_index()
    o = open_opportunities(t, a)
    fam = t["product"][t["product"].launched_on <= a].set_index("product_id").product_family
    q = o.assign(product_family=o.quoted_product_id.map(fam)).groupby(["customer_id", "product_family"]).size().rename("family_open_quotes")
    g = g.join(q, on=["customer_id", "product_family"]).fillna({"family_open_quotes": 0})
    g = g.join(f, on="customer_id", how="inner")
    g.insert(0, "as_of", a)
    return g.reset_index(drop=True)


def ptx_rows(t: dict, a) -> pd.DataFrame:
    """Owned unit x upgrade whose compatibility is 'compatible' and that the unit has not bought yet. 'unknown' and
    'incompatible' pairs never become rows (abstain)."""
    a = pd.Timestamp(a)
    owned = owned_units(t, a)
    f = customer_frame(t, a, owned)
    comp = t["product_compatibility"]
    comp = comp[comp.status == "compatible"].rename(columns={"base_product_id": "product_id"})[["product_id", "upgrade_product_id"]]
    launched = t["product"].set_index("product_id").launched_on
    comp = comp[comp.upgrade_product_id.map(launched) <= a]
    r = owned.dropna(subset=["product_id"]).merge(comp, on="product_id")
    up = t["upgrade_purchase"]
    up = up[up.purchase_date <= a]
    have = pd.MultiIndex.from_frame(up[["unit_id", "upgrade_product_id"]])
    r = r[~pd.MultiIndex.from_frame(r[["unit_id", "upgrade_product_id"]]).isin(have)]
    popularity = up.groupby("upgrade_product_id").size() / max(len(owned), 1)
    r = r.assign(upgrade_popularity=r.upgrade_product_id.map(popularity).fillna(0.0))
    r = r.join(f, on="customer_id", how="inner")
    r.insert(0, "as_of", a)
    return r.drop(columns=["manufactured_on"]).reset_index(drop=True)


def conversion_rows(t: dict, a) -> pd.DataFrame:
    """One row per opportunity open at the origin."""
    a = pd.Timestamp(a)
    o = open_opportunities(t, a).reset_index()
    ev = t["crm_stage_event"]
    ev = ev[ev.event_date <= a].sort_values(["opportunity_id", "sequence"])
    last = ev.drop_duplicates("opportunity_id", keep="last").set_index("opportunity_id")
    o["stage"] = o.opportunity_id.map(last.stage).fillna("lead")
    o["days_in_stage"] = (a - o.opportunity_id.map(last.event_date)).dt.days
    o["age_days"] = (a - o.created_on).dt.days
    o["days_to_close_estimate"] = (o.expected_close_on - a).dt.days
    ce = t["crm_close_estimate"]
    o["estimate_revisions"] = o.opportunity_id.map(ce[ce.effective_date <= a].groupby("opportunity_id").size()).fillna(0)
    act = t["crm_activity"]
    act = act[(act.activity_date <= a) & act.opportunity_id.notna()]
    recent = act[act.activity_date > a - pd.Timedelta(days=90)]
    o["opp_activity_90d"] = o.opportunity_id.map(recent.groupby("opportunity_id").size()).fillna(0)
    o["opp_demo"] = o.opportunity_id.isin(act.opportunity_id[act.activity_type == "demo"]).astype(int)
    fo = t["financing_offer"]
    o["has_financing_offer"] = o.opportunity_id.isin(fo.opportunity_id[fo.effective_on <= a]).astype(int)
    closed = ev[ev.stage.isin(["won", "lost"]) & (ev.event_date > a - pd.DateOffset(months=12))]
    dealer_of = t["crm_opportunity"].set_index("opportunity_id").dealer_id
    rate = closed.assign(d=closed.opportunity_id.map(dealer_of), w=closed.stage == "won").groupby("d").w.mean()
    o["dealer_win_rate_12m"] = o.dealer_id.map(rate)
    o["product_family"] = o.quoted_product_id.map(t["product"][t["product"].launched_on <= a].set_index("product_id").product_family)
    o.insert(0, "as_of", a)
    return o.drop(columns=["product_id", "created_on", "expected_close_on"]).astype({"quoted_value_usd": float})
