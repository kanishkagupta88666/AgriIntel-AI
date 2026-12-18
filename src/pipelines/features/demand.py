"""Point-in-time demand features: territory x product family x target month (horizons 1 to 3). SYNTHETIC data.

At origin (month end) `a`, target month m = a + h months. Everything below is visible at `a`:
retail history <= a; open pipeline by the QUOTED product's family and the close estimate in force; targets planned on or
before a; allocation plans dated on or before a; products launched on or before a. The label (units retailed in m) is
produced separately and only for complete months.
"""
import numpy as np
import pandas as pd

from pipelines.features.dealer import open_opportunities

HORIZONS = (1, 2, 3)
KEYS = ["territory_id", "product_family", "horizon"]
NUMERIC = ["lag_0", "lag_1", "lag_2", "mean_3", "mean_6", "mean_12", "same_month_last_year", "same_month_ly_ratio", "pipe_due_units",
           "pipe_open_units", "target_units", "alloc_units", "products_launched", "target_month", "horizon"]
CATEGORICAL = ["territory_id", "product_family"]
FAMILY_LESS = ("precision_upgrade",)


def monthly_units(t: dict) -> pd.DataFrame:
    """Retail units per month (index) and (territory, family) (columns)."""
    rs = t["retail_sale"][["dealer_id", "unit_id", "sale_date"]]
    rs = rs.merge(t["equipment_unit"][["unit_id", "product_id"]], on="unit_id").merge(t["product"][["product_id", "product_family"]], on="product_id")
    rs = rs.merge(t["dealer"][["dealer_id", "territory_id"]], on="dealer_id")
    return rs.groupby([rs.sale_date.dt.to_period("M"), "territory_id", "product_family"]).size().unstack([1, 2], fill_value=0)


def families(t: dict) -> pd.MultiIndex:
    fam = sorted(set(t["product"].product_family) - set(FAMILY_LESS))
    return pd.MultiIndex.from_product([sorted(t["territory"].territory_id), fam], names=KEYS[:2])


def build_demand_features(t: dict, as_of) -> pd.DataFrame:
    a = pd.Timestamp(as_of)
    m0 = a.to_period("M")
    idx = families(t)
    units = monthly_units({**t, "retail_sale": t["retail_sale"][t["retail_sale"].sale_date <= a]})
    units = units.reindex(columns=idx, fill_value=0).reindex(pd.period_range("2022-01", m0, freq="M"), fill_value=0)
    lag = lambda k: units.iloc[-1 - k].to_numpy(float) if len(units) > k else np.full(len(idx), np.nan)  # noqa: E731
    mean = lambda k: units.iloc[-k:].mean().to_numpy(float)  # noqa: E731
    base = pd.DataFrame({"lag_0": lag(0), "lag_1": lag(1), "lag_2": lag(2), "mean_3": mean(3), "mean_6": mean(6), "mean_12": mean(12)}, index=idx)

    terr = t["dealer"].set_index("dealer_id").territory_id
    fam_of = t["product"][t["product"].launched_on <= a].set_index("product_id").product_family
    o = open_opportunities(t, a)
    o = o.assign(territory_id=o.dealer_id.map(terr), product_family=o.quoted_product_id.map(fam_of), m=o.expected_close_on.dt.to_period("M"))
    base["pipe_open_units"] = o.groupby(KEYS[:2]).size().reindex(idx).fillna(0)
    tg = t["sales_target"]
    tg = tg[tg.planned_on <= a]
    tg = tg.assign(territory_id=tg.dealer_id.map(terr), m=tg.month.dt.to_period("M")).groupby(["m", *KEYS[:2]]).target_retail_units.sum()
    aw = t["allocation_window"]
    aw = aw[aw.planned_on <= a]
    aw = aw.assign(territory_id=aw.dealer_id.map(terr))
    p = t["product"]
    launched = p[p.launched_on <= a].groupby("product_family").size()
    base["products_launched"] = launched.reindex(idx.get_level_values("product_family")).fillna(0).to_numpy()

    out = []
    for h in HORIZONS:
        m = m0 + h
        f = base.copy()
        ly = m - 12
        f["same_month_last_year"] = units.loc[ly].to_numpy(float) if ly in units.index else np.nan
        ly_mean = units.loc[ly - 11:ly].mean() if ly - 11 >= units.index[0] else None
        f["same_month_ly_ratio"] = f.same_month_last_year / ly_mean.to_numpy() if ly_mean is not None else np.nan
        f["same_month_ly_ratio"] = f.same_month_ly_ratio.replace([np.inf, -np.inf], np.nan)
        f["pipe_due_units"] = o[o.m == m].groupby(KEYS[:2]).size().reindex(idx).fillna(0)
        f["target_units"] = tg.loc[m].reindex(idx) if m in tg.index.get_level_values(0) else np.nan
        cover = aw[(aw.window_start <= m.end_time) & (aw.window_end >= m.start_time)]
        f["alloc_units"] = (cover.groupby(KEYS[:2]).planned_units.sum() / 3).reindex(idx)
        f["target_month"], f["horizon"] = m.month, h
        out.append(f.reset_index())
    d = pd.concat(out, ignore_index=True)
    d.insert(0, "as_of", a)
    return d[["as_of", *KEYS[:2], *NUMERIC]]


def labels(t: dict, rows: pd.DataFrame, data_end) -> np.ndarray:
    """Units retailed in the target month; NaN when that month is not complete."""
    units = monthly_units(t)
    end = pd.Timestamp(data_end).to_period("M")
    m = rows.as_of.dt.to_period("M") + rows.horizon.to_numpy()
    out = np.full(len(rows), np.nan)
    for i, (mm, terr, fam) in enumerate(zip(m, rows.territory_id, rows.product_family)):
        if mm <= end:
            out[i] = units.at[mm, (terr, fam)] if mm in units.index and (terr, fam) in units.columns else 0.0
    return out
