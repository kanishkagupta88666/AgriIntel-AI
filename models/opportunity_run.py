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

from models import applicability as A, candidate_run, data, demand, opportunities as O, operations as ops, revenue, train
from models.candidates import CONFIG
from models.study.classify import calibrators, contributions, explanation_rows, study_dir
from models.study.tasks import spec

KEY = {"winback": ["customer_id"], "replacement": ["customer_id", "product_family"], "aftermarket": ["customer_id"], "ptx": ["customer_id", "unit_id", "upgrade_product_id"],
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


EXPLAIN_TOP = 500


def record_key(task: str, row) -> str:
    return "|".join(str(row[c]) for c in O_KEYS[task])


O_KEYS = {"replacement": ["customer_id", "product_family"], "aftermarket": ["customer_id"], "ptx": ["unit_id", "upgrade_product_id"], "conversion": ["opportunity_id"], "winback": ["customer_id"]}


def champion(task: str, t: dict, a) -> dict:
    """The model the comparison study selected on validation (python -m models.study.classify), with its calibrator."""
    d = study_dir()
    saved = joblib.load(d / f"{task}_models.joblib")
    result = json.loads((d / f"{task}.json").read_text())
    serving = CONFIG["serving"].get(task, {})
    s, name = spec(task), serving.get("use", saved["champion"])
    p = s["panel"](t, a)
    sp = {k: p[(p.split == k) & p.y.notna()] for k in ("train", "validation")}
    model = saved["models"].get(name)
    score = model.score if model else (lambda df: np.asarray(s["rules"][name](df, sp["train"]), float))
    how = saved["calibration"].get(name, "platt")
    cal = calibrators(score(sp["validation"]), sp["validation"].y.astype(int).to_numpy())[how]
    return {"champion": name, "study_champion": saved["champion"], "eligibility_only": serving.get("eligibility_only", False), "serving_reason": serving.get("why"), "challenger": saved["challenger"], "calibration": how, "validation_pr_auc": result["results"][name]["validation_pr_auc"],
            "test": result["results"][name]["test"], "model": model, "score": score, "calibrate": cal, "panel": p, "train": sp["train"],
            "background": sp["validation"].head(500), "spec": s}


def explain_top(task: str, champ: dict, now: pd.DataFrame) -> pd.DataFrame:
    """Contributions for the rows a user will see (top 500 by score). A rule is explained by its own inputs."""
    top = now.sort_values("score", ascending=False, kind="stable").head(EXPLAIN_TOP).reset_index(drop=True)
    keys = [record_key(task, r) for r in top.to_dict("records")]
    model, out = champ["model"], []
    if model is None:
        inputs = RULE_INPUTS[champ["champion"]]
        for k, r in zip(keys, top.to_dict("records")):
            out += [{"record_key": k, "rank": i, "feature": c, "value": str(r.get(c)), "contribution": None, "scale": "rule input"} for i, c in enumerate(inputs, 1)]
        return pd.DataFrame(out)
    g, base, scale = contributions(model, top, champ["background"])
    for i, k in enumerate(keys):
        out += explanation_rows(g, i, top.iloc[i], base, scale, k)
    return pd.DataFrame(out)


def input_columns(champ: dict) -> tuple[list, list]:
    """The inputs the served method actually reads: a rule's own inputs, or the model's features."""
    if champ["model"] is None:
        cols = RULE_INPUTS[champ["champion"]]
        return [c for c in cols if c != "stage"], [c for c in cols if c == "stage"]
    return list(champ["spec"]["numeric"]), list(champ["spec"]["categorical"])


RULE_INPUTS = {"rule: age and hours": ["oldest_age", "max_hours", "family_open_quotes"], "rule: trailing parts spend": ["parts_net_12m"],
               "rule: popularity x prior upgrades": ["upgrade_popularity", "upgrades_bought"], "rule: acreage (compatibility + farm size)": ["acres"],
               "rule: compatibility only (random order)": [], "rule: stage win rate": ["stage", "age_days"]}


def growth_list(scores: dict, gates: dict, values: dict) -> pd.DataFrame:
    """Qualified growth opportunities ranked by probability x value; separate from dealer risk. One row per customer and type."""
    out = []
    for kind, d in scores.items():
        v = values[kind](d)
        applicable = d.applicability.isin(["ok", "drift"]) if "applicability" in d else True      # no value claim outside the training range
        q = d.assign(value_usd=v, kind=kind)[(d.probability >= gates[kind]) & applicable]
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
    explanations, inputs = {}, {}
    for task in [*O.TASKS, "winback"]:
        champ = champion(task, t, a)
        p, score, cal = champ["panel"], champ["score"], champ["calibrate"]
        report[task] = {k: champ[k] for k in ("champion", "study_champion", "eligibility_only", "serving_reason", "challenger", "calibration", "validation_pr_auc", "test")}
        now = p[p.split == "inference"].reset_index(drop=True)
        t1 = time.perf_counter()
        scored = score(now)
        now["rule_score"] = now["score"] if "score" in now else np.nan
        now["score"] = scored
        now["probability"] = np.nan if champ["eligibility_only"] else cal(scored)
        numeric, categorical = input_columns(champ)
        ref = A.fit_reference(p[p.split == "train"], p[p.split == "validation"], numeric, categorical)
        now = now.join(A.apply(task, now, ref))
        now.loc[now.action == "withhold", ["probability", "score"]] = np.nan
        report[task]["applicability"] = {k: int(v) for k, v in now.applicability.value_counts().items()}
        report[task]["inference"] = {"rows": int(len(now)), "ms": round((time.perf_counter() - t1) * 1000, 1)}
        if "dealer_id" not in now:
            now["dealer_id"] = now.customer_id.map(home)
        keep = list(dict.fromkeys(KEY[task] + ["dealer_id", "probability", "score", "applicability", "applicability_reason"] + (["family_open_quotes"] if task == "replacement" else [])
                                  + (["parts_net_12m"] if task == "aftermarket" else [])
                                  + (["months_inactive", "inactivity_ratio", "value_36m_usd", "rule_score"] if task == "winback" else [])))
        scores[task] = now[keep]
        explanations[task] = explain_top(task, champ, now[now.action != "withhold"])
        if champ["model"] is not None:
            cols = list(dict.fromkeys(numeric + categorical))
            inputs[task] = now[cols].assign(record_key=[record_key(task, r) for r in now.to_dict("records")], action=now.action)
            inputs[f"{task}_background"] = champ["background"][cols]
        val = p[(p.split == "validation") & p.y.notna()].y.mean()
        gates[task] = float(min(2 * val, val + 0.25))
        models[task] = {"champion": champ["champion"], "model": champ["model"], "calibration": champ["calibration"]}

    demand_preds = pd.read_parquet(root / "models" / active["demand_model_id"] / "predictions.parquet")
    frames = operating_frames(t, a, demand_preds)
    trades = ops.trade_candidates(frames["stock"], frames["need"], frames["brands"], frames["value"], ASSUME["trade"], frames["mile"])
    report["trades"] = ops.check_trades(trades, frames["stock"], frames["need"], frames["brands"]) | \
        {"total_expected_benefit_usd": float(trades.expected_benefit_usd.sum())}
    allocation = ops.allocation_review(frames["stock"], frames["need"], frames["planned"])
    report["allocation"] = allocation.flag.value_counts().to_dict()
    anomalies = ops.lead_anomalies(t["crm_opportunity"], a)
    anomalies = anomalies.assign(month=anomalies.month.dt.to_timestamp(), demand_month=anomalies.demand_month.dt.to_timestamp())
    winback = scores.pop("winback").sort_values(["probability", "customer_id"], ascending=[False, True])
    report["winback_spec_rule_retrospective"] = O.evaluate_winback(t, a)

    price = frames["sales_12m"].groupby("product_family").retail_usd.median()
    # PTx is eligibility only (no usable probability), so it has no expected value and is not in the growth list
    values = {"replacement": lambda d: d.product_family.map(price), "aftermarket": lambda d: d.parts_net_12m / 4}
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

    frames_out = {f"scores_{k}": v for k, v in scores.items()} | {f"explanations_{k}": v for k, v in explanations.items()} | {f"features_{k}": v for k, v in inputs.items()} | {"winback": winback, "anomalies": anomalies, "trades": trades,
                  "allocation": allocation, "scenario_base": frames["scenario_base"], "growth": growth, "territory": territory_mart(t, a, frames)}
    bid = train.model_id("opportunity", "bundle", info["data_build_id"], {"config": CONFIG["assumptions"], "tasks": list(O.TASKS), "z": ops.ANOMALY_Z, "features": 5, "applicability": CONFIG["applicability"], "champions": {k: v["champion"] for k, v in models.items()}})
    card = {"model_id": bid, "data_build_id": info["data_build_id"], "compatible_data_build_ids": [info["data_build_id"]], "as_of": str(a.date()),
            "source_kind": "synthetic", "assumptions": ASSUME, "training": train.TRAINING,
            "features": {k: list(spec(k)["numeric"]) + list(spec(k)["categorical"]) for k in O.TASKS}, "report": report,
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
