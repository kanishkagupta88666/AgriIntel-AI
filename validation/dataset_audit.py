"""Independent dataset audit: inventory, missingness, coverage, realism and determinism.

Read-only. Measures a synthetic build directory (and optionally the public market Silver CSV)
and writes one JSON report. It does not pass or fail data: the pass/fail judge is
`validation.run`. Numbers here feed docs/data/DATA_QUALITY_AUDIT.md.

Usage:
  python -m validation.dataset_audit --data-dir DIR [--market-csv PATH] [--report PATH]
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from .leakage import assign_split

ML_FIRST_ORIGIN = "2023-03-31"  # docs/ml/ML_METHODOLOGY.md section 1: 12 months of lookback features

# Declared primary keys (DATA_CONTRACTS.md); composite keys as tuples.
PK = {"territory": ("territory_id",), "dealer": ("dealer_id",), "dealer_brand": ("dealer_id", "brand"),
      "customer": ("customer_id",), "product": ("product_id",),
      "product_compatibility": ("base_product_id", "upgrade_product_id"), "equipment_unit": ("unit_id",),
      "fleet_ownership": ("ownership_id",), "wholesale_shipment": ("shipment_id",), "retail_sale": ("sale_id",),
      "inventory_movement": ("movement_id",), "inventory_snapshot": ("snapshot_date", "unit_id"),
      "crm_opportunity": ("opportunity_id",), "crm_stage_event": ("stage_event_id",),
      "service_record": ("service_id",), "parts_transaction": ("parts_id",), "upgrade_purchase": ("upgrade_id",),
      "sales_target": ("dealer_id", "product_family", "month"), "synthetic_macro_scenario": ("month", "series_id")}
# Columns where null is a documented, valid state rather than missing data.
EXPECTED_NULL = {
    "product.horsepower": "no HP for hay/forage, planter and upgrades",
    "product.upgrade_name": "whole goods are not upgrades",
    "fleet_ownership.end_date": "open ownership interval (still owned)",
    "retail_sale.opportunity_id": "walk-in sale without a CRM opportunity",
    "inventory_movement.from_dealer_id": "opening and receipt movements have no source dealer",
    "inventory_movement.to_dealer_id": "retail and adjustment movements leave dealer stock",
    "service_record.engine_hours": "families without an hour meter (hay/forage, planter)",
    "parts_transaction.service_id": "counter or shop-supply sale, not a work order",
    "parts_transaction.unit_id": "shop supplies are not tied to a unit",
}


def r(x, n=4):
    return None if x is None or (isinstance(x, float) and np.isnan(x)) else round(float(x), n)


def q(s, qs=(0.05, 0.25, 0.5, 0.75, 0.95)):
    s = pd.Series(s).dropna().astype(float)
    return {"n": int(len(s)), "mean": r(s.mean(), 2), **{f"p{int(k * 100)}": r(s.quantile(k), 2) for k in qs}} if len(s) else {"n": 0}


def inventory(data_dir: Path, t: dict) -> dict:
    out = {}
    for name, df in t.items():
        f = data_dir / f"{name}.parquet"
        meta = pq.ParquetFile(f).metadata
        cols = {}
        for c in df.columns:
            s = df[c]
            nulls = int(s.isna().sum())
            is_text = pd.api.types.is_string_dtype(s) or s.dtype == object
            empty = int((s.dropna().astype(str).str.strip() == "").sum()) if is_text else 0
            neg = int((pd.to_numeric(s, errors="coerce") < 0).sum()) if s.dtype.kind in "if" or str(s.dtype).startswith(("Int", "decimal")) or c.endswith("_usd") else 0
            cols[c] = {"type": str(pq.read_schema(f).field(c).type), "nulls": nulls, "null_pct": r(100 * nulls / max(len(s), 1), 2),
                       "empty_strings": empty, "negatives": neg, "distinct": int(s.nunique(dropna=True)),
                       "null_meaning": EXPECTED_NULL.get(f"{name}.{c}")}
            if "date" in cols[c]["type"]:
                d = pd.to_datetime(s.dropna())
                cols[c]["range"] = [str(d.min().date()), str(d.max().date())] if len(d) else None
        key = list(PK.get(name, ()))
        out[name] = {"rows": len(df), "bytes": f.stat().st_size, "row_groups": meta.num_row_groups,
                     "primary_key": key, "pk_duplicates": int(df.duplicated(key).sum()) if key else None,
                     "duplicate_rows_excluding_pk": int(df.drop(columns=[k for k in key if k.endswith("_id") and len(key) == 1]).duplicated().sum()),
                     "columns": cols}
    return out


def coverage(t: dict, start: str, end: str) -> dict:
    months = pd.period_range(start, end, freq="M")
    rs = t["retail_sale"].assign(m=pd.to_datetime(t["retail_sale"]["sale_date"]).dt.to_period("M"))
    dm = rs.groupby(["dealer_id", "m"]).size()
    full = pd.MultiIndex.from_product([t["dealer"]["dealer_id"], months], names=["dealer_id", "m"])
    zero = dm.reindex(full, fill_value=0)
    prod = t["product"].set_index("product_id")
    unit_fam = t["equipment_unit"].set_index("unit_id")["product_id"].map(prod["product_family"])
    rs["fam"] = rs["unit_id"].map(unit_fam)
    dfm = rs.groupby(["dealer_id", "fam", "m"]).size()
    st = t["sales_target"].assign(m=pd.to_datetime(t["sales_target"]["month"]).dt.to_period("M"))
    carried = st[["dealer_id", "product_family"]].drop_duplicates()
    fams = sorted(prod.loc[prod["is_serialized_whole_good"], "product_family"].unique())
    all_pairs = len(t["dealer"]) * len(fams)
    st_hist = st[st["m"] <= pd.Period(end, "M")]
    exp_cells = len(carried) * len(months)
    sales_without_target = rs.merge(carried, left_on=["dealer_id", "fam"], right_on=["dealer_id", "product_family"], how="left", indicator=True)
    snap = t["inventory_snapshot"]
    snap_weeks = pd.to_datetime(snap["snapshot_date"]).nunique()
    exp_weeks = len(pd.date_range(start, end, freq="W-SUN"))
    return {
        "dealer_months": len(full), "dealer_months_zero_retail": int((zero == 0).sum()),
        "dealer_months_zero_retail_pct": r(100 * (zero == 0).mean(), 2),
        "dealer_family_pairs_carried": len(carried), "dealer_family_pairs_possible": all_pairs,
        "dealer_family_month_cells": exp_cells, "dealer_family_month_zero_retail": int(exp_cells - dfm.reindex(
            pd.MultiIndex.from_frame(carried.merge(pd.DataFrame({"m": months}), how="cross")[["dealer_id", "product_family", "m"]])).notna().sum()),
        "target_cells_history": len(st_hist), "target_cells_expected_history": exp_cells,
        "targets_zero_usd": int((st["target_retail_usd"] == 0).sum()), "targets_zero_units": int((st["target_retail_units"] == 0).sum()),
        "target_month_range": [str(st["m"].min()), str(st["m"].max())],
        "retail_sales_without_matching_target_pair": int((sales_without_target["_merge"] == "left_only").sum()),
        "snapshot_weeks_present": int(snap_weeks), "snapshot_weeks_expected": exp_weeks,
        "customers_never_purchased_in_history": int((~t["customer"]["customer_id"].isin(rs["customer_id"])).sum()),
        "customers_without_owned_unit": int((~t["customer"]["customer_id"].isin(t["fleet_ownership"]["customer_id"])).sum()),
        "units_never_serviced_while_owned": int((~t["fleet_ownership"]["unit_id"].isin(t["service_record"]["unit_id"])).sum()),
    }


def target_miss(t: dict, start: str, end: str, horizon: int = 3) -> dict:
    rs = t["retail_sale"].assign(m=pd.to_datetime(t["retail_sale"]["sale_date"]).dt.to_period("M"))
    rev = rs.groupby(["dealer_id", "m"])["retail_usd"].sum().astype(float)
    st = t["sales_target"].assign(m=pd.to_datetime(t["sales_target"]["month"]).dt.to_period("M"))
    tgt = st.groupby(["dealer_id", "m"])["target_retail_usd"].sum().astype(float)
    rows = []
    for a in pd.date_range(start, end, freq="ME"):
        win = [pd.Period(a, "M") + k for k in range(1, horizon + 1)]
        for d in t["dealer"]["dealer_id"]:
            tv = [tgt.get((d, m)) for m in win]
            if any(v is None or np.isnan(v) for v in tv) or sum(tv) == 0:
                continue
            rows.append((a, d, sum(rev.get((d, m), 0.0) for m in win), sum(tv)))
    df = pd.DataFrame(rows, columns=["as_of", "dealer_id", "revenue", "target"])
    df["split"] = assign_split(df["as_of"], horizon)
    df["miss"] = df["revenue"] < df["target"]
    df["att"] = df["revenue"] / df["target"]
    lab_all = df[df["split"].isin(["train", "validation", "test"])]
    lab = lab_all[lab_all["as_of"] >= pd.Timestamp(ML_FIRST_ORIGIN)]

    def splits(x):
        return {s: {"windows": int(len(g)), "missed": int(g["miss"].sum()), "miss_rate": r(g["miss"].mean()),
                    "median_attainment": r(g["att"].median())} for s, g in x.groupby("split")}
    by_split = splits(lab)
    by_year = {}
    for y, g in rs.groupby(rs["m"].dt.year):
        tt = st[(st["m"].dt.year == y) & (st["m"] <= pd.Period(end, "M"))]["target_retail_usd"].astype(float).sum()
        by_year[int(y)] = r(float(g["retail_usd"].astype(float).sum()) / tt if tt else np.nan)
    per_dealer = lab.groupby("dealer_id")["miss"].mean()
    by_origin_year = {int(y): r(g["miss"].mean()) for y, g in lab_all.groupby(lab_all["as_of"].dt.year)}
    return {"by_split": by_split, "first_origin": ML_FIRST_ORIGIN, "by_split_all_origins": splits(lab_all),
            "miss_rate_by_origin_year_all": by_origin_year, "annual_attainment": by_year, "split_counts": df["split"].value_counts().to_dict(),
            "dealer_miss_rate_range": [r(per_dealer.min()), r(per_dealer.max())]}


def realism(t: dict, end: str) -> dict:
    prod = t["product"].set_index("product_id")
    unit = t["equipment_unit"].set_index("unit_id")
    fam = unit["product_id"].map(prod["product_family"])
    rs = t["retail_sale"].copy()
    rs["fam"] = rs["unit_id"].map(fam)
    rs["gross"] = rs["retail_usd"].astype(float) + rs["discount_usd"].astype(float)
    rs["disc_pct"] = 100 * rs["discount_usd"].astype(float) / rs["gross"]
    rs["d"] = pd.to_datetime(rs["sale_date"])
    ws = t["wholesale_shipment"].set_index("unit_id")
    rs["days_to_sell"] = (rs["d"] - pd.to_datetime(rs["unit_id"].map(ws["received_on"]))).dt.days
    out = {}
    out["retail_price_by_family"] = {f: q(g["retail_usd"].astype(float)) for f, g in rs.groupby("fam")}
    out["discount_pct"] = q(rs["disc_pct"])
    out["corr_discount_pct_vs_days_to_sell"] = r(rs[["disc_pct", "days_to_sell"]].corr().iloc[0, 1])
    out["days_to_sell"] = q(rs["days_to_sell"])
    macro = t["synthetic_macro_scenario"].pivot(index="month", columns="series_id", values="value")
    macro.index = pd.to_datetime(macro.index).to_period("M")
    rs["m"] = rs["d"].dt.to_period("M")
    fm = rs.groupby("m").agg(fin=("finance_flag", "mean"), units=("unit_id", "size"))
    fm = fm.join(macro.astype(float))
    out["finance_share"] = r(rs["finance_flag"].mean())
    out["corr_monthly_finance_share_vs_synthetic_rate"] = r(fm["fin"].corr(fm["synthetic_interest_rate_pct"]))
    out["corr_monthly_units_vs_synthetic_rate"] = r(fm["units"].corr(fm["synthetic_interest_rate_pct"]))
    out["corr_monthly_units_vs_synthetic_crop_index"] = r(fm["units"].corr(fm["synthetic_crop_price_index"]))
    cust = t["customer"].set_index("customer_id")
    rs["acres"] = rs["customer_id"].map(cust["acres"])
    out["corr_finance_flag_vs_customer_acres"] = r(rs["finance_flag"].astype(float).corr(np.log(rs["acres"])))
    out["finance_share_by_discount_quartile"] = {str(k): r(v) for k, v in rs.groupby(pd.qcut(rs["disc_pct"], 4, labels=False))["finance_flag"].mean().items()}
    # seasonality and regions
    out["retail_units_by_calendar_month_index"] = {int(k): r(v, 3) for k, v in (rs.groupby(rs["d"].dt.month).size() / (len(rs) / 12)).items()}
    dl = t["dealer"].set_index("dealer_id")
    rs["terr"] = rs["dealer_id"].map(dl["territory_id"])
    yrs = (pd.Timestamp(end) - pd.Timestamp("2022-01-01")).days / 365.25
    dealers_per_terr = dl["territory_id"].value_counts()
    out["territory_retail_usd_per_dealer_year"] = {k: r(v / dealers_per_terr[k] / yrs, 0) for k, v in rs.groupby("terr")["retail_usd"].sum().astype(float).items()}
    rev_d = rs.groupby("dealer_id")["retail_usd"].sum().astype(float) / yrs
    out["dealer_annual_retail_usd_by_size_band"] = {k: q(rev_d.reindex(g.index)) for k, g in dl.groupby("size_band")}
    out["dealer_annual_retail_usd_gini"] = r(gini(rev_d.to_numpy()))
    monthly = rs.groupby(["dealer_id", "m"])["retail_usd"].sum().astype(float).unstack(fill_value=0)
    out["dealer_monthly_revenue_cv_median"] = r((monthly.std(axis=1) / monthly.mean(axis=1)).median())
    out["customer_acres_by_segment"] = {k: q(g["acres"]) for k, g in t["customer"].groupby("crop_segment")}
    # fleet, utilization and service
    sv = t["service_record"].copy()
    sv["d"] = pd.to_datetime(sv["service_date"])
    sv["age_y"] = (sv["d"] - pd.to_datetime(sv["unit_id"].map(unit["manufactured_on"]))).dt.days / 365.25
    sv["fam"] = sv["unit_id"].map(fam)
    h = sv.dropna(subset=["engine_hours"]).copy()
    h["hpy"] = h["engine_hours"].astype(float) / h["age_y"].clip(lower=0.25)
    out["engine_hours_per_year_by_family"] = {f: q(g["hpy"]) for f, g in h.groupby("fam")}
    multi = h.groupby("unit_id").filter(lambda g: len(g) >= 3)
    ratio_cv = multi.groupby("unit_id")["hpy"].agg(lambda s: s.std() / s.mean() if s.mean() else np.nan)
    out["engine_hours_within_unit_rate_cv_median"] = r(ratio_cv.median(), 6)
    out["engine_hours_units_with_3plus_readings"] = int(ratio_cv.notna().sum())
    own = t["fleet_ownership"]
    o_end = pd.to_datetime(own["end_date"]).fillna(pd.Timestamp(end))
    o_start = pd.to_datetime(own["start_date"]).clip(lower=pd.Timestamp("2022-01-01"))
    exposure = ((o_end - o_start).dt.days.clip(lower=0) / 365.25).groupby(own["unit_id"]).sum()
    svc_n = sv.groupby("unit_id").size().reindex(exposure.index, fill_value=0)
    age_now = (pd.Timestamp(end) - pd.to_datetime(exposure.index.map(unit["manufactured_on"]))).days / 365.25
    out["service_visits_per_unit_year"] = r(svc_n.sum() / exposure.sum())
    out["corr_service_rate_vs_unit_age"] = r(pd.Series((svc_n / exposure.replace(0, np.nan)).to_numpy()).corr(pd.Series(np.asarray(age_now))))
    out["service_type_share_by_age_band"] = {str(k): g["service_type"].value_counts(normalize=True).round(3).to_dict()
                                             for k, g in sv.groupby(pd.cut(sv["age_y"], [0, 3, 8, 15, 40]), observed=True)}
    out["installed_fleet_age_at_history_end"] = q(age_now[own.groupby("unit_id")["end_date"].apply(lambda s: s.isna().any()).reindex(exposure.index).to_numpy()])
    pt = t["parts_transaction"]
    out["parts_lines_per_service_linked"] = r(pt["service_id"].notna().sum() / len(sv))
    out["parts_net_usd_by_category"] = {k: q(g["net_usd"].astype(float)) for k, g in pt.groupby("category")}
    # replacement / trade-in, purchase intervals
    closed = own.dropna(subset=["end_date"])
    tr_age = (pd.to_datetime(closed["end_date"]) - pd.to_datetime(closed["unit_id"].map(unit["manufactured_on"]))).dt.days / 365.25
    out["traded_in_units"] = int(len(closed))
    out["trade_in_unit_age_years"] = q(tr_age)
    buys = rs.sort_values("d").groupby("customer_id")["d"].apply(lambda s: s.diff().dt.days.dropna()).reset_index(drop=True)
    out["repeat_purchase_interval_days"] = q(buys)
    out["customers_with_2plus_purchases"] = int((rs.groupby("customer_id").size() >= 2).sum())
    # trade-in triggered by fleet age? compare age of traded vs all owned same-family units at sale time (proxy: all legacy)
    legacy = own[own["acquisition_type"] == "legacy_opening"]
    leg_age = (pd.Timestamp("2022-01-01") - pd.to_datetime(legacy["unit_id"].map(unit["manufactured_on"]))).dt.days / 365.25
    out["legacy_fleet_age_at_2022"] = q(leg_age)
    # CRM conversion
    se = t["crm_stage_event"]
    term = se[se["stage"].isin(["won", "lost"])]
    out["crm_terminal_won_share"] = r((term["stage"] == "won").mean())
    out["crm_open_at_history_end"] = int(len(t["crm_opportunity"]) - term["opportunity_id"].nunique())
    paths = se.sort_values(["opportunity_id", "sequence"]).groupby("opportunity_id")["stage"].agg("->".join)
    won_paths = paths[paths.str.endswith("won")].value_counts(normalize=True)
    out["crm_won_path_shares"] = {k: r(v) for k, v in won_paths.head(5).items()}
    op = t["crm_opportunity"].set_index("opportunity_id")
    lost_ids = term.loc[term["stage"] == "lost", "opportunity_id"]
    won_ids = term.loc[term["stage"] == "won", "opportunity_id"]
    cyc = lambda ids: (pd.to_datetime(term.set_index("opportunity_id").loc[ids, "event_date"]) - pd.to_datetime(op.loc[ids, "created_on"])).dt.days  # noqa: E731
    out["crm_cycle_days_won"] = q(cyc(won_ids))
    out["crm_cycle_days_lost"] = q(cyc(lost_ids))
    # upgrades (PTx)
    up = t["upgrade_purchase"]
    cu = t["customer"].assign(bought=t["customer"]["customer_id"].isin(up["customer_id"]))
    out["upgrade_buyer_share_by_acres_quartile"] = {str(k): r(v) for k, v in cu.groupby(pd.qcut(cu["acres"], 4, labels=False))["bought"].mean().items()}
    out["upgrade_buyer_share_by_segment"] = {k: r(v) for k, v in cu.groupby("crop_segment")["bought"].mean().items()}
    # inventory health
    snap = t["inventory_snapshot"]
    last = snap[snap["snapshot_date"] == snap["snapshot_date"].max()]
    out["inventory_last_snapshot"] = {"date": str(last["snapshot_date"].max()), "units": int(len(last)),
                                      "days_in_stock": q(last["days_in_stock"]), "over_180": int((last["days_in_stock"] > 180).sum()),
                                      "over_365": int((last["days_in_stock"] > 365).sum())}
    avg_stock = snap.groupby("snapshot_date").size().mean()
    out["stock_turn_per_year"] = r(len(rs) / yrs / avg_stock, 2)
    mv = t["inventory_movement"]
    trf = mv[mv["event_type"] == "transfer"]
    out["transfers"] = int(len(trf))
    sold_after = rs.set_index("unit_id")["d"].reindex(trf["unit_id"]) - pd.to_datetime(trf["event_date"]).to_numpy()
    out["transfer_days_to_sale"] = q(sold_after.dt.days)
    out["transfer_sold_within_60d_share"] = r((sold_after.dt.days <= 60).mean())
    return out


def gini(x):
    x = np.sort(np.asarray(x, float))
    n = len(x)
    return (2 * np.arange(1, n + 1) - n - 1).dot(x) / (n * x.sum()) if n and x.sum() else np.nan


def market(path: Path, start: str, end: str) -> dict:
    m = pd.read_csv(path)
    out = {"rows": len(m), "columns": list(m.columns), "by_source": {}}
    months = pd.period_range(start, end, freq="M")
    for (src, ser), g in m.groupby(["source_id", "series_id"]):
        ps = pd.to_datetime(g["period_start"])
        gaps = ps.sort_values().diff().dt.days.dropna()
        freq_monthly = len(gaps) > 0 and 27 <= gaps.median() <= 32 and ps.dt.to_period("M").nunique() == len(g)
        miss = sorted(set(map(str, months)) - set(map(str, ps.dt.to_period("M")))) if freq_monthly else None
        out["by_source"][f"{src}|{ser}"] = {
            "rows": len(g), "geography": sorted(g["geography_id"].astype(str).unique())[:5],
            "n_geographies": int(g["geography_id"].nunique()), "unit": sorted(g["unit"].astype(str).unique()),
            "period": [str(ps.min().date()), str(ps.max().date())],
            "available_on_null": int(g["available_on"].isna().sum()) if "available_on" in g else None,
            "value_null": int(g["value"].isna().sum()),
            "missing_months_in_history": (len(miss) if miss is not None else None),
            "missing_months_sample": (miss[:6] if miss else None)}
    out["available_on_null_total"] = int(m["available_on"].isna().sum()) if "available_on" in m else None
    out["duplicate_keys"] = int(m.duplicated(["source_id", "series_id", "geography_id", "period_start", "vintage_id"]).sum()) if "vintage_id" in m else None
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data-dir", type=Path, required=True)
    ap.add_argument("--market-csv", type=Path)
    ap.add_argument("--report", type=Path)
    a = ap.parse_args(argv)
    man = json.loads((a.data_dir / "manifest.json").read_text())
    start, end = man["history_start"], man["history_end"]
    t = {p.stem: pd.read_parquet(p) for p in sorted(a.data_dir.glob("*.parquet"))}
    rep = {"build_id": man["build_id"], "profile": man["profile"], "seed": man["seed"],
           "generator_version": man["generator_version"], "history": [start, end],
           "total_rows": sum(len(v) for v in t.values()),
           "inventory": inventory(a.data_dir, t), "coverage": coverage(t, start, end),
           "target_miss_3m": target_miss(t, start, end, man.get("forecast_horizon_months", 3)),
           "realism": realism(t, end)}
    if a.market_csv:
        rep["market_observation"] = market(a.market_csv, start, end)
    txt = json.dumps(rep, indent=1, default=str)
    if a.report:
        a.report.parent.mkdir(parents=True, exist_ok=True)
        a.report.write_text(txt + "\n")
    print(json.dumps({k: rep[k] for k in ("build_id", "total_rows")} | {"target_miss": rep["target_miss_3m"]["by_split"]}, default=str))


if __name__ == "__main__":
    main()
