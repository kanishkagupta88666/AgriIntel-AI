"""Evidence on the approved candidates for the already-trained seed-42 preview models. Nothing is refitted on test data.

    python -m models.evaluate_candidates

Writes artifacts/evaluation/ml/v2/evidence.json: seed 7/2026 robustness (frozen models), feature ablations (validation only),
priority-ranking backtest (test origins), leakage checks on real candidate data, service latency (cold/warm) and inference time.
"""
import json
import time
from datetime import date

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score

from contracts.models import Scope
from models import candidate_run, candidates, data, demand, evaluation as ev, features, revenue, risk
from models.candidates import CONFIG
from pipelines.features.dealer import V2_COLUMNS
from services import commercial, metrics, predictions
from services.cache import QueryCache
from validation.leakage import check_truncation_invariance

GROUPS = {"schema_v2": V2_COLUMNS, "crm_pipeline": ["pipe_lead", "pipe_quote", "pipe_negotiation", "pipe_value_usd", "conv_12m", "pipe_due_value_usd", "pipe_due_count", "pipe_overdue_share"],
          "targets": ["target_next3m", "attain_3m", "attain_6m", "attain_12m", "seasonal_naive_attainment", "target_next3m_over_rev12"],
          "inventory": ["stock_units", "aged_180", "aged_365", "floorplan_60d", "mos_proxy"],
          "service_parts": ["service_labor_3m", "service_labor_12m", "parts_net_3m", "parts_net_12m"]}
DEMAND_GROUPS = {"crm_pipeline": ["pipe_due_units", "pipe_open_units"], "targets": ["target_units"], "allocation": ["alloc_units"],
                 "lags": ["lag_0", "lag_1", "lag_2"], "seasonality": ["same_month_last_year", "same_month_ly_ratio", "target_month"]}


def ablations(panel, dpanel) -> dict:
    """Validation only (never test): drop one feature group, refit at the selected hyperparameters."""
    sp = risk.labelled(panel)
    tr, va = sp["train"], sp["validation"]
    full = list(features.NUMERIC)
    out = {"risk_validation_pr_auc": {}, "demand_validation_wape": {}}
    for name, drop in {"none": [], **GROUPS}.items():
        keep = [c for c in full if c not in drop]
        features.NUMERIC[:] = keep
        try:
            pre, clf = risk.fit_logistic(tr, 1.0)
            out["risk_validation_pr_auc"][name] = float(average_precision_score(va.label_miss_3m.astype(int), risk.margin("logistic", pre, clf, va)))
        finally:
            features.NUMERIC[:] = full
    d = {s: dpanel[(dpanel.split == s) & dpanel.units.notna()] for s in ("train", "validation")}
    full = list(demand.F.NUMERIC)
    for name, drop in {"none": [], **DEMAND_GROUPS}.items():
        demand.F.NUMERIC[:] = [c for c in full if c not in drop]
        try:
            pre, m = demand.fit(d["train"], d["validation"], "count:poisson", 4)
            out["demand_validation_wape"][name] = float(ev.wape(d["validation"].units, np.maximum(m.predict(pre.transform(d["validation"])), 0)))
        finally:
            demand.F.NUMERIC[:] = full
    return out


def ranking_backtest(root) -> dict:
    """Per test origin: share of the best achievable realized shortfall captured by the top k, and precision (dealer did miss)."""
    a = json.loads((root / "gold" / "active.json").read_text())
    p = pd.read_parquet(root / "models" / a["risk_model_id"] / "predictions.parquet")
    test = p[(p.evaluation_role == "test") & p.realized_shortfall_usd.notna()]
    out, rng = {}, np.random.default_rng(CONFIG["seed"])
    rows = {k: {m: [] for m in ("priority", "expected_shortfall", "probability", "projected_shortfall", "random")} for k in (3, 10)}
    prec = {k: {m: [] for m in rows[3]} for k in (3, 10)}
    for as_of, g in test.groupby("as_of"):
        r = commercial.rank_priorities(Scope(as_of_date=pd.Timestamp(as_of).date()), 10_000, weighted=True, root=root).rows
        rank = pd.Series({x["dealer_id"]: x["rank"] for x in r})
        orders = {"priority": g.dealer_id.map(rank).to_numpy(), "expected_shortfall": -g.expected_shortfall_usd.to_numpy(),
                  "probability": -g.risk_probability.to_numpy(), "projected_shortfall": -g.projected_shortfall_usd.to_numpy(), "random": rng.permutation(len(g))}
        real = g.realized_shortfall_usd.to_numpy()
        for k in rows:
            ideal = np.sort(real)[::-1][:k].sum()
            for m, key in orders.items():
                idx = np.argsort(key, kind="stable")[:k]
                rows[k][m].append(real[idx].sum() / ideal if ideal else np.nan)
                prec[k][m].append(float((real[idx] > 0).mean()))
    for k in rows:
        out[f"top{k}"] = {m: {"shortfall_capture": float(np.nanmean(v)), "precision": float(np.mean(prec[k][m]))} for m, v in rows[k].items()}
    out["origins"] = int(test.as_of.nunique())
    return out


def latency(root) -> dict:
    cache = QueryCache()
    s = Scope(as_of_date=date(2026, 10, 31))
    pid = predictions.rank_risks(s, 1, root=root).rows[0]["prediction_id"]
    calls = [(metrics.get_sales_metrics, ()), (metrics.get_dealer_performance, ()), (metrics.get_inventory_health, ()),
             (predictions.predict_dealer_risk, ()), (predictions.rank_risks, (10,)), (commercial.rank_priorities, (3,)),
             (commercial.forecast_demand, ()), (commercial.compare_dealers, ()), (commercial.get_crm_stage_metrics, ())]
    out = {}
    for fn, args in calls:
        cold, warm = [], []
        for _ in range(20):
            t = time.perf_counter()
            fn(s, *args, root=root)
            cold.append((time.perf_counter() - t) * 1000)
        cache.call(fn, s, *args, root=root)
        for _ in range(100):
            t = time.perf_counter()
            cache.call(fn, s, *args, root=root)
            warm.append((time.perf_counter() - t) * 1000)
        out[fn.__name__] = {f"{k}_{q}_ms": round(float(np.percentile(v, n)), 2) for k, v in (("cold", cold), ("warm", warm)) for q, n in (("p50", 50), ("p95", 95))}
    t = time.perf_counter()
    predictions.explain_prediction(pid, root=root)
    out["explain_prediction_first_ms"] = round((time.perf_counter() - t) * 1000, 2)
    out["cache"] = cache.stats()
    out["note"] = "cold = uncached service call in a warm process (OS file cache warm); warm = QueryCache hit"
    return out


def main() -> None:
    root = candidate_run.preview_root()
    active = json.loads((root / "gold" / "active.json").read_text())
    rid, fid = active["risk_model_id"], active["forecast_model_id"]
    dm = joblib.load(root / "models" / active["demand_model_id"] / "model.joblib")
    tables, info = data.load_tables(root)
    panel = features.build_panel(tables, pd.date_range(features.FIRST_ORIGIN, info["as_of_date"], freq="ME"), info["as_of_date"])
    dpanel = demand.panel(tables, info["as_of_date"])
    out = {"data_build_id": info["data_build_id"], "models": {"risk": rid, "forecast": fid, "demand": active["demand_model_id"]}, "robustness": {}}

    for r in CONFIG["robustness"]:
        t, i = candidates.load(r["build_id"])
        panel_r = features.build_panel(t, pd.date_range(features.FIRST_ORIGIN, i["as_of_date"], freq="ME"), i["as_of_date"])
        card = json.loads((root / "models" / rid / "card.json").read_text())
        rk, fc = joblib.load(root / "models" / rid / "model.joblib"), joblib.load(root / "models" / fid / "model.joblib")
        te = risk.labelled(panel_r)["test"]
        m = risk.margin(rk["kind"], rk["pre"], rk["clf"], te)
        prob = 1 / (1 + np.exp(-(rk["platt"][0] * m + rk["platt"][1])))
        y = te.label_miss_3m.astype(int).to_numpy()
        rv = revenue.labelled(panel_r)["test"]
        pt = revenue.xgb_forecast(fc["pre"], fc["model"], rv) if fc["system"] == "xgboost" else revenue.baseline_forecast("seasonal_naive", rv)
        dp = demand.panel(t, i["as_of_date"])
        dt = dp[(dp.split == "test") & dp.units.notna()]
        pdm = demand.predict(dm, dt)
        out["robustness"][str(r["seed"])] = {
            "build_id": r["build_id"], "risk": {**ev.classification_metrics(y, prob, card["threshold"]), "brier": float(np.mean((prob - y) ** 2))},
            "revenue": {"wape": ev.wape(rv.label_revenue_next3m, pt), "seasonal_naive_wape": ev.wape(rv.label_revenue_next3m, revenue.baseline_forecast("seasonal_naive", rv))},
            "demand": demand.metrics(dt, pdm, *demand.interval(dm, dt, pdm)) | {"seasonal_naive_wape": ev.wape(dt.units, demand.predict({"system": "seasonal_naive"}, dt))}}

    out["ablations_validation_only"] = ablations(panel, dpanel)
    out["ranking_backtest_test_origins"] = ranking_backtest(root)
    out["leakage_on_seed42"] = {}
    for name, fn, keys in (("dealer_features", features.build_features, ["dealer_id"]),
                           ("demand_features", demand.F.build_demand_features, ["territory_id", "product_family", "horizon"])):
        t0 = time.perf_counter()
        r = check_truncation_invariance(fn, tables, ["2023-09-30", "2025-03-31", "2026-07-31"], keys)
        out["leakage_on_seed42"][name] = {"status": r.status, "detail": str(r), "seconds": round(time.perf_counter() - t0, 1)}
    out["latency"] = latency(root)
    rk = joblib.load(root / "models" / rid / "model.joblib")
    one = panel[panel.as_of == info["as_of_date"]]
    t0 = time.perf_counter()
    for _ in range(50):
        risk.margin(rk["kind"], rk["pre"], rk["clf"], one)
    out["inference"] = {"risk_batch_rows": len(one), "risk_batch_ms": round((time.perf_counter() - t0) / 50 * 1000, 3), "peak_rss_mb": candidate_run.peak_mb()}
    (candidate_run.REPORTS / "evidence.json").write_text(json.dumps(out, indent=2, default=str))
    print(json.dumps(out, indent=1, default=str))


if __name__ == "__main__":
    main()
