"""Behaviour realism indicators (audit R1 to R8, G-03/04/07/23) computed from a Bronze build's actual tables.

    python -m pipelines.gold.profile_realism --data-dir DIR [--data-dir DIR ...] --out artifacts/evaluation/data_audit/realism_<version>.json

Each indicator is a description of what the simulator does, not a target it was tuned to. Nothing here is a model score.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

TABLES = ["retail_sale", "fleet_ownership", "equipment_unit", "service_record", "customer", "upgrade_purchase", "product", "sales_target", "wholesale_shipment"]


def indicators(T: dict) -> dict:
    d = {k: pd.to_datetime(v.sale_date) if k == "retail_sale" else None for k, v in T.items() if k == "retail_sale"}
    rs, own, eu, sv, cu, up, prod = (T[k] for k in ("retail_sale", "fleet_ownership", "equipment_unit", "service_record", "customer", "upgrade_purchase", "product"))
    rs = rs.assign(sale_date=pd.to_datetime(rs.sale_date))
    own = own.assign(start_date=pd.to_datetime(own.start_date), end_date=pd.to_datetime(own.end_date))
    eu = eu.assign(manufactured_on=pd.to_datetime(eu.manufactured_on)).set_index("unit_id")
    sv = sv.assign(service_date=pd.to_datetime(sv.service_date), engine_hours=pd.to_numeric(sv.engine_hours, errors="coerce"))
    out = {}
    # R1 utilisation: within-unit variation of hours per year of age
    s = sv.join(eu.manufactured_on, on="unit_id").dropna(subset=["engine_hours"])
    s["age"] = (s.service_date - s.manufactured_on).dt.days / 365.25
    s = s[s.age > 0.25]
    s["hpy"] = s.engine_hours / s.age
    g = s.groupby("unit_id").hpy.agg(["std", "mean", "count"])
    g = g[g["count"] > 2]
    out["R1_within_unit_hours_per_year_cv_mean"] = float((g["std"] / g["mean"]).mean())
    out["R1_hours_monotone_violations"] = int((s.sort_values(["unit_id", "service_date"]).groupby("unit_id").engine_hours.diff() < 0).sum())
    # R2 service vs age: visits per owned unit-year by age band, and correlation of visit age with unit age at a random owned day
    o = own.copy()
    o["lo"] = o.start_date.clip(lower=pd.Timestamp("2022-01-01"))
    o["hi"] = o.end_date.fillna(pd.Timestamp("2026-10-31")).clip(upper=pd.Timestamp("2026-10-31"))
    o = o.join(eu.manufactured_on, on="unit_id")
    o["mid_age"] = ((o.lo + (o.hi - o.lo) / 2) - o.manufactured_on).dt.days / 365.25
    o["years"] = ((o.hi - o.lo).dt.days.clip(lower=0)) / 365.25
    vis = sv.groupby("unit_id").size()
    o["visits"] = o.unit_id.map(vis).fillna(0)
    o = o[o.years > 0.3]
    o["rate"] = o.visits / o.years
    bands = pd.cut(o.mid_age, [-1, 2, 5, 9, 14, 40])
    out["R2_visits_per_unit_year_by_age_band"] = {str(k): round(float(v), 3) for k, v in o.groupby(bands, observed=True).apply(lambda x: x.visits.sum() / x.years.sum()).items()}
    out["R2_corr_visit_rate_with_age"] = float(np.corrcoef(o.mid_age, o.rate)[0, 1])
    rep = sv.groupby(pd.cut(((sv.service_date - sv.join(eu.manufactured_on, on="unit_id").manufactured_on).dt.days / 365.25), [-1, 2, 5, 9, 14, 40]), observed=True).service_type.apply(lambda x: (x == "repair").mean())
    out["R2_repair_share_by_age_band"] = {str(k): round(float(v), 3) for k, v in rep.items()}
    # G-03 replacement: age of traded-in units at trade-in
    ended = own[own.end_date.notna() & (own.acquisition_type != "legacy_opening") | own.end_date.notna()].join(eu.manufactured_on, on="unit_id")
    age_end = (ended.end_date - ended.manufactured_on).dt.days / 365.25
    out["G03_trade_ins"] = int(len(ended))
    out["G03_trade_in_age_years_p5_p50_p95"] = [round(float(x), 2) for x in age_end.quantile([.05, .5, .95])]
    out["G03_share_trade_ins_under_1_year_old"] = float((age_end < 1).mean())
    # G-04 purchase cycle
    srt = rs.sort_values(["customer_id", "sale_date"])
    gap = srt.groupby("customer_id").sale_date.diff().dt.days.dropna()
    out["G04_repeat_interval_days_p5_p50_p95"] = [round(float(x), 0) for x in gap.quantile([.05, .5, .95])]
    out["G04_share_of_repeat_intervals_under_90_days"] = float((gap < 90).mean())
    fam = rs.assign(fam=rs.unit_id.map(eu.product_id).map(T["product"].set_index("product_id").product_family)).sort_values(["customer_id", "fam", "sale_date"])
    fg = fam.groupby(["customer_id", "fam"]).sale_date.diff().dt.days.dropna()
    out["G04_same_family_repeat_interval_days_p5_p50_p95"] = [round(float(x), 0) for x in fg.quantile([.05, .5, .95])]
    out["G04_share_of_same_family_repeats_under_90_days"] = float((fg < 90).mean())
    pc = rs.groupby("customer_id").size().reindex(cu.customer_id).fillna(0)
    out["G04_customers_with_no_purchase_share"] = float((pc == 0).mean())
    out["G04_purchases_per_customer_p50_p95_max"] = [float(pc.quantile(.5)), float(pc.quantile(.95)), float(pc.max())]
    c = cu.set_index("customer_id")
    q = pd.qcut(c.acres, 4, labels=False, duplicates="drop")
    out["G04_purchases_per_customer_by_acres_quartile"] = {int(k): round(float(v), 3) for k, v in pc.groupby(q).mean().items()}
    # G-07 PTx
    up_c = up.groupby("customer_id").size().reindex(c.index).fillna(0)
    units_c = own.groupby("customer_id").size().reindex(c.index).fillna(0)
    out["G07_ptx_buyer_share_by_acres_quartile"] = {int(k): round(float((up_c[q == k] > 0).mean()), 4) for k in sorted(q.unique())}
    out["G07_ptx_per_owned_unit_by_acres_quartile"] = {int(k): round(float(up_c[q == k].sum() / max(units_c[q == k].sum(), 1)), 4) for k in sorted(q.unique())}
    out["G07_ptx_per_owned_unit_by_crop"] = {k: round(float(up_c[c.crop_segment == k].sum() / max(units_c[c.crop_segment == k].sum(), 1)), 4) for k in sorted(c.crop_segment.unique())}
    out["G07_units_with_repeat_ptx_share"] = float((up.groupby("unit_id").size() > 1).mean())
    # volumes and target attainment
    tg = T["sales_target"]
    out["retail_sales"] = int(len(rs))
    out["retail_usd"] = float(rs.retail_usd.sum())
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data-dir", type=Path, action="append", required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    res = {}
    for d in a.data_dir:
        res[json.loads((d / "manifest.json").read_text())["build_id"]] = indicators({t: pd.read_parquet(d / f"{t}.parquet") for t in TABLES})
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(res, indent=2))
    for k, v in res.items():
        print(k); [print("  ", x, y) for x, y in v.items()]
