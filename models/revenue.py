"""Dealer 3-month revenue forecast: seasonal naive vs XGBoost (docs/ml/ML_METHODOLOGY.md section 3, dealer grain).

Target: retail revenue (net of discount, USD) summed over the next 3 complete months after the origin, the same window as
the risk label. The model predicts the ratio to a size base (trailing-12-month revenue / 4) with median (absolute-error)
regression weighted by that base, so the loss it minimizes is the absolute USD error that WAPE and MAE report.
Chronological split, validation-only selection, one test evaluation. All data is SYNTHETIC.
"""
import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder

from models import evaluation as ev
from models.features import CATEGORICAL

SEED = 42
XGB_GRID = [(d, w) for d in (2, 3, 4) for w in (1, 5)]
RATIO_FEATURES = ["r_3m", "r_6m", "r_ly_window", "r_ly_prev", "r_target", "r_pipe_value", "r_service_12m", "r_stock"]
PLAIN_FEATURES = ["yoy_3m", "attain_3m", "attain_6m", "attain_12m", "seasonal_naive_attainment", "target_next3m_over_rev12",
                  "conv_12m", "mos_proxy", "month_of_origin", "tenure_years", "brand_count"]
FEATURES = RATIO_FEATURES + PLAIN_FEATURES
BASELINES = ("seasonal_naive", "trailing_3m", "trailing_12m_quarter")


def base_of(df: pd.DataFrame) -> np.ndarray:
    return np.maximum(df.rev_12m.to_numpy() / 4.0, 1.0)


def design(df: pd.DataFrame) -> pd.DataFrame:
    b = base_of(df)
    d = pd.DataFrame(index=df.index)
    d["r_3m"], d["r_6m"] = df.rev_3m / b, df.rev_6m / (2 * b)
    d["r_ly_window"], d["r_ly_prev"] = df.rev_next3_last_year / b, df.rev_3m_last_year / b
    d["r_target"] = df.target_next3m / b
    d["r_pipe_value"], d["r_service_12m"] = df.pipe_value_usd / b, df.service_labor_12m / b
    d["r_stock"] = df.stock_units / (df.units_12m / 12 + 1)
    for c in PLAIN_FEATURES:
        d[c] = df[c]
    return d


def pre_fit(df: pd.DataFrame) -> ColumnTransformer:
    ct = ColumnTransformer([("num", "passthrough", FEATURES), ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CATEGORICAL)])
    return ct.fit(pd.concat([design(df), df[CATEGORICAL]], axis=1))


def matrix(pre, df: pd.DataFrame) -> np.ndarray:
    return pre.transform(pd.concat([design(df), df[CATEGORICAL]], axis=1))


def baseline_forecast(name: str, df: pd.DataFrame) -> np.ndarray:
    return {"seasonal_naive": df.rev_next3_last_year, "trailing_3m": df.rev_3m,
            "trailing_12m_quarter": df.rev_12m / 4.0}[name].to_numpy(float)


def xgb_forecast(pre, model, df: pd.DataFrame) -> np.ndarray:
    return np.maximum(model.predict(matrix(pre, df)), 0.0) * base_of(df)


def fit_xgb(train: pd.DataFrame, valid: pd.DataFrame, depth: int, mcw: int):
    pre = pre_fit(train)
    m = xgb.XGBRegressor(objective="reg:absoluteerror", tree_method="hist", n_estimators=500, learning_rate=0.05, max_depth=depth,
                         min_child_weight=mcw, subsample=0.8, eval_metric="mae", early_stopping_rounds=30, random_state=SEED, n_jobs=4)
    m.fit(matrix(pre, train), train.label_revenue_next3m.to_numpy() / base_of(train), sample_weight=base_of(train),
          eval_set=[(matrix(pre, valid), valid.label_revenue_next3m.to_numpy() / base_of(valid))],
          sample_weight_eval_set=[base_of(valid)], verbose=False)
    return pre, m


def labelled(panel: pd.DataFrame) -> dict:
    ok = panel[panel.label_revenue_next3m.notna()]
    return {s: ok[ok.split == s].reset_index(drop=True) for s in ("train", "validation", "test")}


def _m(y, p) -> dict:
    return {"n": int(len(y)), "actual_usd": float(np.sum(y)), "wape": ev.wape(y, p), "mae_usd": ev.mae(y, p), "bias": ev.bias(y, p)}


def train_and_evaluate(panel: pd.DataFrame, bootstrap: int = 1000) -> dict:
    sp = labelled(panel)
    tr, va, te = sp["train"], sp["validation"], sp["test"]
    yva, yte = va.label_revenue_next3m.to_numpy(), te.label_revenue_next3m.to_numpy()
    cand = {}
    for d, w in XGB_GRID:
        pre, m = fit_xgb(tr, va, d, w)
        cand[f"xgboost depth={d} mcw={w}"] = (pre, m, {"max_depth": d, "min_child_weight": w, "n_trees": int(m.best_iteration) + 1},
                                              ev.wape(yva, xgb_forecast(pre, m, va)))
    name = min(cand, key=lambda n: cand[n][3])
    pre, model, hyper, vwape = cand[name]

    fc = {n: (lambda df, n=n: baseline_forecast(n, df)) for n in BASELINES} | {"xgboost": lambda df: xgb_forecast(pre, model, df)}
    vb = pd.DataFrame({"dealer_id": va.dealer_id, "y": yva, "naive": fc["seasonal_naive"](va), "xg": fc["xgboost"](va)})
    diff = ev.cluster_bootstrap(vb, lambda d: ev.wape(d.y, d.naive) - ev.wape(d.y, d.xg), n=bootstrap, seed=SEED)
    chosen = "xgboost" if diff["lo"] > 0 else "seasonal_naive"
    point = fc[chosen]

    resid = (yva - point(va)) / base_of(va)  # empirical residuals in units of the size base, for intervals and expected shortfall
    q10, q90 = (float(x) for x in np.quantile(resid, [0.1, 0.9]))
    lo_te, hi_te = point(te) + q10 * base_of(te), point(te) + q90 * base_of(te)
    report = {
        "splits": {s: {"rows": len(d), "origins": int(d.as_of.nunique()), "dealers": int(d.dealer_id.nunique()),
                       "zero_revenue_rows": int((d.label_revenue_next3m == 0).sum())} for s, d in sp.items()},
        "candidates": {n: {"validation_wape": float(c[3]), "hyper": c[2]} for n, c in cand.items()},
        "selected_xgboost": {"name": name, "hyper": hyper, "validation_wape": float(vwape)},
        "validation_paired_wape_gain_seasonal_naive_minus_xgboost": diff, "chosen_system": chosen,
        "chosen_rule": "XGBoost only if the dealer-cluster bootstrap 95% CI of its validation WAPE improvement over seasonal naive excludes 0; otherwise seasonal naive",
        "interval_80": {"residual_q10_over_base": q10, "residual_q90_over_base": q90,
                        "test_coverage": float(np.mean((yte >= lo_te) & (yte <= hi_te))), "nominal": 0.8},
        "split_metrics": {s: {n: _m(d.label_revenue_next3m.to_numpy(), f(d)) for n, f in fc.items()} for s, d in (("validation", va), ("test", te))},
        "by_year": [], "by_segment": [], "bootstrap": {}}
    allr = pd.concat([tr.assign(role="train (in-sample)"), va.assign(role="validation"), te.assign(role="test")], ignore_index=True)
    allr["year"] = pd.to_datetime(allr.as_of).dt.year
    for (y, role), d in allr.groupby(["year", "role"]):
        d = d.reset_index(drop=True)
        report["by_year"].append({"year_of_origin": int(y), "role": role, "rows": len(d),
                                  **{n: _m(d.label_revenue_next3m.to_numpy(), f(d)) for n, f in fc.items() if n in ("seasonal_naive", "xgboost")}})
    for seg in ("size_band", "territory_id"):
        for val, d in te.groupby(seg):
            d = d.reset_index(drop=True)
            report["by_segment"].append({"segment": seg, "value": str(val), "rows": len(d),
                                         **{n: _m(d.label_revenue_next3m.to_numpy(), f(d)) for n, f in fc.items() if n in ("seasonal_naive", "xgboost")}})
    tb = pd.DataFrame({"dealer_id": te.dealer_id, "y": yte, "naive": fc["seasonal_naive"](te), "xg": fc["xgboost"](te)})
    fns = {"seasonal_naive_wape": lambda d: ev.wape(d.y, d.naive), "xgboost_wape": lambda d: ev.wape(d.y, d.xg),
           "wape_gain_seasonal_naive_minus_xgboost": lambda d: ev.wape(d.y, d.naive) - ev.wape(d.y, d.xg)}
    report["bootstrap"] = {k: ev.cluster_bootstrap(tb, f, n=bootstrap, seed=SEED) for k, f in fns.items()}
    return {"pre": pre, "model": model, "chosen": chosen, "residuals": resid, "report": report, "forecast": fc}
