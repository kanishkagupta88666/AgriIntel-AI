"""Build the immutable opportunity bundle for the preview root: ranker scores, win-back, anomalies, trades, allocation,
scenario inputs, growth list and territory mart. Requires `python -m models.candidate_run` first. SYNTHETIC data.

    python -m models.opportunity_run
"""
import json
import time

import joblib
import numpy as np
import pandas as pd
import xgboost as xgb

from models import candidate_run, data, demand, opportunities as O, operations as ops, revenue, train
from models.candidates import CONFIG

KEY = {"replacement": ["customer_id", "product_family"], "aftermarket": ["customer_id"], "ptx": ["customer_id", "unit_id", "upgrade_product_id"],
       "conversion": ["opportunity_id", "customer_id", "dealer_id", "product_family", "stage", "quoted_value_usd"]}
ASSUME = CONFIG["assumptions"]


def shap_global(booster, X, names) -> dict:
    """Mean |TreeSHAP| per design column (XGBoost's exact pred_contribs), largest 12. Describes the model, not causes."""
    c = booster.predict(xgb.DMatrix(X), pred_contribs=True)[:, :-1]
    s = pd.Series(np.abs(c).mean(axis=0), index=names).sort_values(ascending=False).head(12)
    return {k: float(v) for k, v in s.items()}


def operating_frames(t: dict, a: pd.Timestamp, demand_preds: pd.DataFrame) -> dict:
    """Stock, dealer forecast need, brand rights, unit values, planned allocation and costs as known at `a`."""
    product, dealer = t["product"], t["dealer"]
    snap = t["inventory_snapshot"]
    snap = snap[snap.snapshot_date <= a]
    snap = snap[snap.snapshot_date == snap.snapshot_date.max()]
    stock = snap[["unit_id", "dealer_id", "product_id", "days_in_stock"]].merge(product[["product_id", "product_family", "brand"]], on="product_id") \
        .merge(dealer[["dealer_id", "territory_id"]], on="dealer_id")
    rs = t["retail_sale"]
    rs = rs[(rs.sale_date <= a) & (rs.sale_date > a - pd.DateOffset(months=12))]
    rs = rs.merge(t["equipment_unit"][["unit_id", "product_id"]], on="unit_id").merge(product[["product_id", "product_family"]], on="product_id") \
        .merge(dealer[["dealer_id", "territory_id"]], on="dealer_id")
    cost = t["product_cost"][t["product_cost"].effective_date <= a].sort_values("effective_date").drop_duplicates("product_id", keep="last").set_index("product_id").dealer_cost_usd
    share = rs.groupby(["territory_id", "product_family", "dealer_id"]).size()
    share = share / share.groupby(level=[0, 1]).transform("sum")
    terr = demand_preds[pd.to_datetime(demand_preds.as_of) == a].groupby(["territory_id", "product_family"]).forecast_units.sum()
    need = share.rename("share").reset_index().join(terr, on=["territory_id", "product_family"])
    need["forecast_units"] = need.share * need.forecast_units
    brands = set(map(tuple, t["dealer_brand"][["dealer_id", "brand"]].to_numpy()))
    margin = (rs.retail_usd - rs.product_id.map(cost)).groupby(rs.product_family).median()
    value = stock[["unit_id"]].assign(dealer_cost_usd=stock.product_id.map(cost), margin_usd=stock.product_family.map(margin)).fillna(0.0)
    aw = t["allocation_window"]
    end = a + pd.offsets.MonthEnd(3)
    aw = aw[(aw.planned_on <= a) & (aw.window_end > a) & (aw.window_start <= end)]
    days = (aw.window_end.clip(upper=end) - aw.window_start.clip(lower=a + pd.Timedelta(days=1))).dt.days + 1
    planned = aw.assign(planned_units=aw.planned_units * days / ((aw.window_end - aw.window_start).dt.days + 1)) \
        .groupby(["dealer_id", "product_family"], as_index=False).planned_units.sum()
    dc = t["dealer_cost_assumption"]
    mile = dc[(dc.cost_kind == "transport_per_mile") & (dc.effective_start <= a)].sort_values("effective_start").groupby("dealer_id").amount_usd.last().to_dict()
    price = rs.groupby("product_family").retail_usd.median()
    fam_cost = rs.product_id.map(cost).groupby(rs.product_family).median()
    fin = rs[rs.finance_flag.astype(bool)]
    base = need.assign(price_usd=need.product_family.map(price), cost_usd=need.product_family.map(fam_cost),
                       finance_share=need.product_family.map(rs.groupby("product_family").finance_flag.mean()),
                       rate_pct=need.product_family.map(fin.groupby("product_family").finance_rate_pct.median()),
                       term_months=need.product_family.map(fin.groupby("product_family").finance_term_months.median()),
                       down_usd=need.product_family.map(fin.groupby("product_family").finance_down_payment_usd.median()))
    return {"stock": stock, "need": need, "brands": brands, "value": value, "planned": planned, "mile": mile, "scenario_base": base, "sales_12m": rs}


def territory_mart(t: dict, a: pd.Timestamp, frames: dict) -> pd.DataFrame:
    """Market view by territory. Synthetic geography only: no coordinates, competitor or public market share."""
    d = t["dealer"].set_index("dealer_id")
    cur = frames["sales_12m"]
    prev = t["retail_sale"]
    prev = prev[(prev.sale_date <= a - pd.DateOffset(months=12)) & (prev.sale_date > a - pd.DateOffset(months=24))]
    cust = t["customer"][t["customer"].registered_on <= a]
    cust = cust.assign(territory_id=cust.home_dealer_id.map(d.territory_id))
    m = t["territory"][["territory_id", "name"]].set_index("territory_id")
    m["dealers"] = d.groupby("territory_id").size()
    m["customers"], m["customer_acres"] = cust.groupby("territory_id").size(), cust.groupby("territory_id").acres.sum()
    m["retail_usd_12m"], m["retail_units_12m"] = cur.groupby("territory_id").retail_usd.sum(), cur.groupby("territory_id").size()
    m["retail_usd_prior_12m"] = prev.groupby(prev.dealer_id.map(d.territory_id)).retail_usd.sum()
    m["yoy_change"] = m.retail_usd_12m / m.retail_usd_prior_12m - 1
    m["units_per_1000_acres"] = m.retail_units_12m / (m.customer_acres / 1000)
    m["forecast_units_3m"] = frames["need"].groupby("territory_id").forecast_units.sum()
    return m.reset_index()


def growth_list(scores: dict, gates: dict, values: dict) -> pd.DataFrame:
    """Qualified growth opportunities ranked by probability x value; separate from dealer risk. One row per customer and type."""
    out = []
    for kind, d in scores.items():
        v = values[kind](d)
        q = d.assign(value_usd=v, kind=kind)[d.probability >= gates[kind]]
        if kind == "replacement":
            q = q[q.family_open_quotes == 0]      # already being worked in the CRM
        q = q.assign(expected_value_usd=q.probability * q.value_usd,
                     item=q[{"replacement": "product_family", "ptx": "upgrade_product_id", "aftermarket": "kind"}[kind]])
        q = q.sort_values("expected_value_usd", ascending=False).drop_duplicates("customer_id")
        out.append(q[["kind", "customer_id", "dealer_id", "item", "probability", "value_usd", "expected_value_usd"]])
    return pd.concat(out).sort_values(["expected_value_usd", "customer_id"], ascending=[False, True]).reset_index(drop=True)


def main():
    t0 = time.perf_counter()
    root = candidate_run.preview_root()
    active = json.loads((root / "gold" / "active.json").read_text())
    t, info = data.load_tables(root)
    a = info["as_of_date"]
    home = t["customer"].set_index("customer_id").home_dealer_id
    models, report, scores, gates, frames_out = {}, {}, {}, {}, {}
    for task in O.TASKS:
        p = O.panel(task, t, a)
        f = O.fit(task, p)
        test = p[(p.split == "test") & p.y.notna()]
        report[task] = {"chosen": f["chosen"], "validation_pr_auc": f["validation_pr_auc"], "train_seconds": f["train_seconds"],
                        "splits": {s: {"rows": int((p.split == s).sum()), "positives": float(p[(p.split == s)].y.sum())} for s in ("train", "validation", "test")},
                        "test": O.evaluate(task, f, test)}
        if task == "ptx":
            report[task]["train_negative_sample"] = O.NEGATIVE_SAMPLE
        now = p[p.split == "inference"].reset_index(drop=True)
        t1 = time.perf_counter()
        now["probability"] = f["calibrate"](f["score"](now))
        report[task]["inference"] = {"rows": int(len(now)), "ms": round((time.perf_counter() - t1) * 1000, 1)}
        now["score"] = f["score"](now)
        if "dealer_id" not in now:
            now["dealer_id"] = now.customer_id.map(home)
        keep = list(dict.fromkeys(KEY[task] + ["dealer_id", "probability", "score"] + (["family_open_quotes"] if task == "replacement" else [])
                                  + (["parts_net_12m"] if task == "aftermarket" else [])))
        scores[task] = now[keep]
        val = p[(p.split == "validation") & p.y.notna()].y.mean()
        gates[task] = float(min(2 * val, val + 0.25))
        pre, bst = f["objects"]["xgboost"]
        report[task]["global_shap_xgboost"] = shap_global(bst.get_booster(), pre.transform(now.iloc[::max(len(now) // 2000, 1)]), pre.get_feature_names_out())
        lpre, lr = f["objects"]["logistic"]
        models[task] = {"chosen": f["chosen"], "logistic": (lpre, lr), "xgboost": (pre, bst), "stage_rate": f["objects"]["stage_rate"],
                        "platt": [f["calibrate"].a, f["calibrate"].b]}

    demand_preds = pd.read_parquet(root / "models" / active["demand_model_id"] / "predictions.parquet")
    frames = operating_frames(t, a, demand_preds)
    trades = ops.trade_candidates(frames["stock"], frames["need"], frames["brands"], frames["value"], ASSUME["trade"], frames["mile"])
    report["trades"] = ops.check_trades(trades, frames["stock"], frames["need"], frames["brands"]) | \
        {"total_expected_benefit_usd": float(trades.expected_benefit_usd.sum())}
    allocation = ops.allocation_review(frames["stock"], frames["need"], frames["planned"])
    report["allocation"] = allocation.flag.value_counts().to_dict()
    anomalies = ops.lead_anomalies(t["crm_opportunity"], a)
    anomalies = anomalies.assign(month=anomalies.month.dt.to_timestamp(), demand_month=anomalies.demand_month.dt.to_timestamp())
    winback = O.winback(t, a)
    winback["dealer_id"] = winback.customer_id.map(home)
    report["winback"] = O.evaluate_winback(t, a)

    price = frames["sales_12m"].groupby("product_family").retail_usd.median()
    up = t["upgrade_purchase"]
    up_price = up[up.purchase_date <= a].groupby("upgrade_product_id").net_usd.median()
    values = {"replacement": lambda d: d.product_family.map(price), "ptx": lambda d: d.upgrade_product_id.map(up_price),
              "aftermarket": lambda d: d.parts_net_12m / 4}
    growth = growth_list({k: scores[k] for k in values}, gates, values)
    report["growth"] = {"rows": int(len(growth)), "by_kind": growth.kind.value_counts().to_dict(), "probability_gates": gates}

    dm = joblib.load(root / "models" / active["demand_model_id"] / "model.joblib")
    if dm["system"] == "xgboost":
        dp = demand.panel(t, a)
        dp = dp[dp.split == "inference"]
        report["demand_global_shap"] = shap_global(dm["model"].get_booster(), dm["pre"].transform(dp), dm["pre"].get_feature_names_out())
    fc = joblib.load(root / "models" / active["forecast_model_id"] / "model.joblib")
    if fc["system"] == "xgboost":
        fv = pd.read_parquet(root / "models" / active["risk_model_id"] / "feature_values.parquet")
        report["revenue_global_shap"] = shap_global(fc["model"].get_booster(), revenue.matrix(fc["pre"], fv), fc["pre"].get_feature_names_out())

    frames_out = {f"scores_{k}": v for k, v in scores.items()} | {"winback": winback, "anomalies": anomalies, "trades": trades,
                  "allocation": allocation, "scenario_base": frames["scenario_base"], "growth": growth, "territory": territory_mart(t, a, frames)}
    bid = train.model_id("opportunity", "bundle", info["data_build_id"], {"config": CONFIG["assumptions"], "tasks": list(O.TASKS), "z": ops.ANOMALY_Z, "features": 2})
    card = {"model_id": bid, "data_build_id": info["data_build_id"], "compatible_data_build_ids": [info["data_build_id"]], "as_of": str(a.date()),
            "source_kind": "synthetic", "assumptions": ASSUME, "training": train.TRAINING,
            "features": {k: v["numeric"] + v["categorical"] for k, v in O.TASKS.items()}, "report": report,
            "limitations": ["Synthetic data only.", "PTx purchase signal is very weak: treat its probabilities as near the base rate.",
                            "Win-back ranking does not predict who returns better than the eligibility rule alone.",
                            "Trade distances, carrying rate and scenario elasticities are assumptions, not estimates.",
                            "Anomaly precision on labelled scenarios is low: flags are triage prompts."]}

    def write(d):
        joblib.dump(models, d / "models.joblib")
        for name, df in frames_out.items():
            df.to_parquet(d / f"{name}.parquet", index=False)
        (d / "card.json").write_text(json.dumps(card, indent=2, default=str))
    if (root / "models" / bid).exists():
        raise SystemExit(f"{bid} exists and is immutable; use a fresh preview folder to rebuild")
    train._publish_dir(root, bid, write)
    active["opportunity_bundle_id"] = bid
    (root / "gold" / "active.json").write_text(json.dumps(active, indent=2))
    card["wall_seconds"], card["peak_rss_mb"] = round(time.perf_counter() - t0, 1), candidate_run.peak_mb()
    (candidate_run.REPORTS / "opportunity_report.json").write_text(json.dumps(card, indent=2, default=str))
    print(json.dumps({"bundle": bid, "trades": report["trades"], "allocation": report["allocation"], "growth": report["growth"],
                      "winback": report["winback"], "wall_seconds": card["wall_seconds"], "peak_rss_mb": card["peak_rss_mb"]}, indent=1, default=str))


if __name__ == "__main__":
    main()
