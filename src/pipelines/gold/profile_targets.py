"""Why target-miss rates differ by year (investigation of the 77-80% train and 42-51% test miss rates).

    python -m pipelines.gold.profile_targets --data-dir DIR [--data-dir DIR ...] --out artifacts/evaluation/data_audit/target_miss_causes.json

Targets are set each 15 October from the previous Oct-Sep sales, grown by about 4%. This script measures, per target year, the
realised year-on-year volume change the plan could not see, the macro demand multiplier of the planning window against the target
year, and how many dealer-family plans were missed. Descriptive only: no target or demand parameter is changed.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd


def causes(d: Path) -> dict:
    rs = pd.read_parquet(d / "retail_sale.parquet", columns=["unit_id", "dealer_id", "sale_date", "retail_usd"])
    eu = pd.read_parquet(d / "equipment_unit.parquet", columns=["unit_id", "product_id"])
    pr = pd.read_parquet(d / "product.parquet", columns=["product_id", "product_family"])
    tg = pd.read_parquet(d / "sales_target.parquet")
    mc = pd.read_parquet(d / "synthetic_macro_scenario.parquet").pivot(index="month", columns="series_id", values="value")
    rs["sale_date"] = pd.to_datetime(rs.sale_date)
    rs = rs.merge(eu, on="unit_id").merge(pr, on="product_id")
    mc.index = pd.to_datetime(mc.index)
    mult = np.exp(0.6 * (mc.synthetic_crop_price_index - 1) - 0.04 * (mc.synthetic_interest_rate_pct - 2))
    tg["month"] = pd.to_datetime(tg.month)
    end = rs.sale_date.max()
    out = {}
    for y in range(2023, 2027):
        win = (rs.sale_date >= f"{y - 2}-10-01") & (rs.sale_date <= f"{y - 1}-09-30")
        cur = (rs.sale_date >= f"{y}-01-01") & (rs.sale_date <= min(pd.Timestamp(f"{y}-12-31"), end))
        months = 12 if pd.Timestamp(f"{y}-12-31") <= end else end.month
        t = tg[(tg.month.dt.year == y) & (tg.month <= end)]
        rev_y = rs[cur].groupby(["dealer_id", "product_family"]).retail_usd.sum()
        t_y = t.groupby(["dealer_id", "product_family"]).target_retail_usd.sum()
        j = pd.concat([rev_y.rename("rev"), t_y.rename("target")], axis=1).dropna()
        j = j[j.target > 0]
        out[str(y)] = {"months_observed": int(months), "planning_window_units": int(win.sum()), "target_year_units_observed": int(cur.sum()),
                       "target_year_revenue_over_target": float(j.rev.sum() / j.target.sum()),
                       "dealer_family_plans_missed_share": float((j.rev < j.target).mean()),
                       "macro_demand_multiplier_planning_window_mean": float(mult[(mult.index >= f"{y - 2}-10-01") & (mult.index <= f"{y - 1}-09-30")].mean()),
                       "macro_demand_multiplier_target_year_mean": float(mult[(mult.index >= f"{y}-01-01") & (mult.index <= f"{y}-{months:02d}-28")].mean())}
        o = out[str(y)]
        o["macro_multiplier_change_target_vs_window"] = o["macro_demand_multiplier_target_year_mean"] / o["macro_demand_multiplier_planning_window_mean"] - 1
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data-dir", type=Path, action="append", required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    res = {json.loads((d / "manifest.json").read_text())["build_id"]: causes(d) for d in a.data_dir}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(res, indent=2))
    for b, v in res.items():
        print(b)
        for y, o in v.items():
            print("  ", y, {k: round(x, 3) if isinstance(x, float) else x for k, x in o.items() if k in ("target_year_revenue_over_target", "dealer_family_plans_missed_share", "macro_multiplier_change_target_vs_window", "months_observed")})
