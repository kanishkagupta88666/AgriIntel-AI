"""Point-in-time dealer-month features and labels (docs/ml/ML_METHODOLOGY.md sections 1 and 2).

All data is SYNTHETIC. `build_features(tables, as_of)` may read only information available at the end of
`as_of` (a month end): it filters every table by `as_of` itself, and `validation.leakage.check_truncation_invariance`
proves it in the tests. `build_labels` is the only function that looks forward, and its columns all start
with `label_` so they can never be mistaken for features.

No synthetic macro columns and no public observations are used: the macro table is not yet truncated by the
independent validator (audit gap G-10) and 96% of public rows have no release date, so neither is point-in-time safe.
"""
import numpy as np
import pandas as pd

from pipelines.features.dealer import V2_COLUMNS, dealer_extras
from validation.leakage import assign_split

HORIZON = 3
FIRST_ORIGIN = pd.Timestamp("2023-03-31")  # 15 months of history exist for the year-on-year features

NUMERIC = [
    "rev_1m", "rev_3m", "rev_6m", "rev_12m", "units_3m", "units_12m", "rev_3m_last_year", "yoy_3m",
    "rev_next3_last_year", "attain_3m", "attain_6m", "attain_12m", "target_next3m", "seasonal_naive_attainment",
    "target_next3m_over_rev12", "pipe_lead", "pipe_quote", "pipe_negotiation", "pipe_value_usd", "conv_12m",
    "stock_units", "aged_180", "aged_365", "floorplan_60d", "mos_proxy", "service_labor_3m", "service_labor_12m",
    "parts_net_3m", "parts_net_12m", "capacity_units", "tenure_years", "brand_count", "month_of_origin"]
NUMERIC += V2_COLUMNS   # schema v2 (pipelines/features/dealer.py); all missing on v1 snapshots
CATEGORICAL = ["territory_id", "size_band"]
FEATURE_COLUMNS = NUMERIC + CATEGORICAL
LABELS = ["label_miss_3m", "label_revenue_next3m", "label_target_next3m", "label_realized_shortfall_usd"]


def _mi(ts) -> np.ndarray:
    ts = pd.to_datetime(ts)
    return (ts.dt.year * 12 + ts.dt.month - 1).to_numpy()


def _monthly(df: pd.DataFrame, date_col: str, **aggs) -> pd.DataFrame:
    d = df.assign(m=_mi(df[date_col]))
    return d.groupby(["dealer_id", "m"]).agg(**aggs).reset_index()


def _win(mon: pd.DataFrame, col: str, lo: int, hi: int) -> pd.Series:
    d = mon[(mon.m >= lo) & (mon.m <= hi)]
    return d.groupby("dealer_id")[col].sum()


def _covered(mon: pd.DataFrame, lo: int, hi: int) -> pd.Series:
    d = mon[(mon.m >= lo) & (mon.m <= hi)]
    return d.groupby("dealer_id")["m"].nunique()


def _ratio(num: pd.Series, den: pd.Series) -> pd.Series:
    return (num / den.where(den > 0)).astype(float)


def _target_sum(tg_mon: pd.DataFrame, lo: int, hi: int) -> pd.Series:
    """Sum of targets over whole months lo..hi; undefined if any month has no target or the sum is 0."""
    s, n = _win(tg_mon, "target", lo, hi), _covered(tg_mon, lo, hi)
    return s.where((n == hi - lo + 1) & (s > 0))


def _targets(t: dict, as_of: pd.Timestamp) -> pd.DataFrame:
    tg = t["sales_target"]
    tg = tg[tg.planned_on <= as_of]  # a target planned after the origin does not exist yet
    return _monthly(tg, "month", target=("target_retail_usd", "sum"))


def build_features(t: dict, as_of) -> pd.DataFrame:
    """One row per dealer open at `as_of`. Features only; see `build_labels` for outcomes."""
    a = pd.Timestamp(as_of)
    m0 = a.year * 12 + a.month - 1
    dealers = t["dealer"][t["dealer"].opened_on <= a]
    f = dealers[["dealer_id", "territory_id", "size_band", "capacity_units"]].copy().set_index("dealer_id")
    f["tenure_years"] = ((a - dealers.set_index("dealer_id").opened_on).dt.days / 365.25).astype(float)
    f["brand_count"] = t["dealer_brand"].groupby("dealer_id").size().reindex(f.index).fillna(0).astype(int)
    f["month_of_origin"] = a.month
    idx = f.index

    rs = t["retail_sale"]
    rs = rs[rs.sale_date <= a]
    mon = _monthly(rs, "sale_date", rev=("retail_usd", "sum"), units=("retail_usd", "size"))
    z = lambda s: s.reindex(idx).fillna(0.0)  # noqa: E731  valid zero activity, not missing data
    for k, name in ((1, "rev_1m"), (3, "rev_3m"), (6, "rev_6m"), (12, "rev_12m")):
        f[name] = z(_win(mon, "rev", m0 - k + 1, m0))
    f["units_3m"], f["units_12m"] = z(_win(mon, "units", m0 - 2, m0)), z(_win(mon, "units", m0 - 11, m0))
    f["rev_3m_last_year"] = z(_win(mon, "rev", m0 - 14, m0 - 12))
    f["yoy_3m"] = (_ratio(f.rev_3m, f.rev_3m_last_year) - 1).reindex(idx)
    f["rev_next3_last_year"] = z(_win(mon, "rev", m0 - 11, m0 - 9))  # the same calendar months a year earlier

    tg = _targets(t, a)
    for k in (3, 6, 12):
        f[f"attain_{k}m"] = _ratio(f[f"rev_{k}m"], _target_sum(tg, m0 - k + 1, m0).reindex(idx))
    f["target_next3m"] = _target_sum(tg, m0 + 1, m0 + HORIZON).reindex(idx)
    f["seasonal_naive_attainment"] = _ratio(f.rev_next3_last_year, f.target_next3m)
    f["target_next3m_over_rev12"] = _ratio(f.target_next3m, f.rev_12m)

    ev = t["crm_stage_event"]
    ev = ev[ev.event_date <= a].sort_values(["opportunity_id", "sequence"])
    opp = t["crm_opportunity"]
    opp = opp[opp.created_on <= a].set_index("opportunity_id")
    last = ev.groupby("opportunity_id").tail(1).set_index("opportunity_id")
    stage = last.stage.reindex(opp.index).fillna("lead")
    is_open = ~stage.isin(["won", "lost"])
    o = opp.assign(stage=stage)[is_open]
    for s in ("lead", "quote", "negotiation"):
        f[f"pipe_{s}"] = z(o[o.stage == s].groupby("dealer_id").size()).astype(int)
    f["pipe_value_usd"] = z(o.groupby("dealer_id").quoted_value_usd.sum())
    term = ev[ev.stage.isin(["won", "lost"]) & (ev.event_date > a - pd.DateOffset(months=12))]
    term = term.assign(dealer_id=term.opportunity_id.map(opp.dealer_id))
    won = term.assign(won=(term.stage == "won")).groupby("dealer_id").won.mean()
    f["conv_12m"] = won.reindex(idx)

    snap = t["inventory_snapshot"]
    snap = snap[snap.snapshot_date <= a]
    if len(snap):
        s = snap[snap.snapshot_date == snap.snapshot_date.max()]
        g = s.groupby("dealer_id")
        f["stock_units"] = z(g.size()).astype(int)
        f["aged_180"] = z(s[s.days_in_stock > 180].groupby("dealer_id").size()).astype(int)
        f["aged_365"] = z(s[s.days_in_stock > 365].groupby("dealer_id").size()).astype(int)
        fp = s[s.floorplan_expiry_on.notna() & (s.floorplan_expiry_on <= s.snapshot_date + pd.Timedelta(days=60))]
        f["floorplan_60d"] = z(fp.groupby("dealer_id").size()).astype(int)
    else:
        for c in ("stock_units", "aged_180", "aged_365", "floorplan_60d"):
            f[c] = 0
    f["mos_proxy"] = _ratio(f.stock_units.astype(float), f.units_12m / 12)  # proxy: trailing sales, not a forecast

    sv = t["service_record"]
    sm = _monthly(sv[sv.service_date <= a], "service_date", v=("labor_usd", "sum"))
    pt = t["parts_transaction"]
    pm = _monthly(pt[pt.transaction_date <= a], "transaction_date", v=("net_usd", "sum"))
    for k in (3, 12):
        f[f"service_labor_{k}m"] = z(_win(sm, "v", m0 - k + 1, m0))
        f[f"parts_net_{k}m"] = z(_win(pm, "v", m0 - k + 1, m0))
    f = f.join(dealer_extras(t, a, idx, f.units_3m))
    f.insert(0, "as_of", a)
    return f.reset_index()[["dealer_id", "as_of", *FEATURE_COLUMNS]]


def build_labels(t: dict, as_of, data_end) -> pd.DataFrame:
    """Outcomes over the next 3 complete months. Null unless the whole window is observed (`data_end`)."""
    a = pd.Timestamp(as_of)
    m0 = a.year * 12 + a.month - 1
    dealers = t["dealer"][t["dealer"].opened_on <= a].dealer_id
    out = pd.DataFrame({"dealer_id": dealers.to_numpy(), "as_of": a}).set_index("dealer_id")
    e = pd.Timestamp(data_end)
    complete = m0 + HORIZON <= e.year * 12 + e.month - 1
    out[LABELS] = np.nan
    if complete:
        rs = t["retail_sale"]
        mon = _monthly(rs, "sale_date", rev=("retail_usd", "sum"))
        rev = _win(mon, "rev", m0 + 1, m0 + HORIZON).reindex(out.index).fillna(0.0)
        tgt = _target_sum(_targets(t, a), m0 + 1, m0 + HORIZON).reindex(out.index)
        out["label_revenue_next3m"], out["label_target_next3m"] = rev, tgt
        out["label_miss_3m"] = (rev < tgt).astype(float).where(tgt.notna())
        out["label_realized_shortfall_usd"] = (tgt - rev).clip(lower=0).where(tgt.notna())
    return out.reset_index()


def build_panel(t: dict, origins, data_end) -> pd.DataFrame:
    """Features and labels for every origin, with the chronological split of the outcome window."""
    parts = []
    for a in pd.DatetimeIndex(origins):
        f = build_features(t, a)
        parts.append(f.merge(build_labels(t, a, data_end).drop(columns="as_of"), on="dealer_id"))
    p = pd.concat(parts, ignore_index=True)
    p["split"] = assign_split(p["as_of"], HORIZON, data_end=data_end).to_numpy()
    return p
