"""Forecasting comparison: dealer 3-month retail revenue and territory x family monthly units (and dealer x family sparsity).

    python -m models.study.forecast

Hyperparameters are chosen on validation; test is previously inspected. SARIMA is not included (statsmodels is not in the
lock file). Exponential smoothing, Croston and SBA are implemented here. All data is SYNTHETIC.
"""
import json
import time

import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import PoissonRegressor, TweedieRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from models import candidate_run, data, demand, evaluation as ev, features, revenue
from models.study.classify import SEED, study_dir
from pipelines.features import demand as F


def metrics(df: pd.DataFrame, y, p, scale) -> dict:
    """`scale`: per-row in-sample seasonal-naive MAE of the row's series (MASE denominator); NaN or 0 rows are left out."""
    y, p = np.asarray(y, float), np.asarray(p, float)
    e = p - y
    both = np.abs(y) + np.abs(p)
    ok = np.isfinite(scale) & (np.asarray(scale) > 0)
    return {"n": int(len(y)), "actual_total": float(y.sum()), "mae": float(np.abs(e).mean()), "median_ae": float(np.median(np.abs(e))),
            "rmse": float(np.sqrt((e**2).mean())), "wape": float(np.abs(e).sum() / y.sum()) if y.sum() else None,
            "smape": float(np.mean(np.where(both > 0, 2 * np.abs(e) / np.where(both > 0, both, 1), 0.0))),
            "mase": float(np.mean(np.abs(e[ok]) / np.asarray(scale)[ok])) if ok.any() else None,
            "r2": float(1 - (e**2).sum() / ((y - y.mean()) ** 2).sum()) if y.std() > 0 else None,
            "mean_error": float(e.mean()), "aggregate_bias": float(e.sum() / y.sum()) if y.sum() else None, "zero_actual_share": float((y == 0).mean())}


def pinball(y, q, level) -> float:
    d = np.asarray(y, float) - np.asarray(q, float)
    return float(np.mean(np.maximum(level * d, (level - 1) * d)))


def interval(y, lo, hi) -> dict:
    y = np.asarray(y, float)
    return {"coverage_80": float(np.mean((y >= lo) & (y <= hi))), "mean_width": float(np.mean(hi - lo)),
            "pinball_q10": pinball(y, lo, 0.1), "pinball_q90": pinball(y, hi, 0.9)}


def holt_winters(y: np.ndarray, h: int, alpha: float, beta: float, gamma: float, m: int = 12) -> np.ndarray:
    """Additive Holt-Winters; needs at least one full season. Returns the h-step path."""
    level, trend, season = y[:m].mean(), 0.0, list(y[:m] - y[:m].mean())
    for t in range(m, len(y)):
        s = season[t - m]
        new = alpha * (y[t] - s) + (1 - alpha) * (level + trend)
        trend = beta * (new - level) + (1 - beta) * trend
        season.append(gamma * (y[t] - new) + (1 - gamma) * s)
        level = new
    return np.maximum([level + (k + 1) * trend + season[len(y) - m + k % m] for k in range(h)], 0.0)


def croston(y: np.ndarray, alpha: float, sba: bool) -> float:
    """Croston's intermittent-demand rate (flat forecast); SBA multiplies by (1 - alpha/2)."""
    nz = np.flatnonzero(y)
    if not len(nz):
        return 0.0
    size, gap, last = y[nz[0]], nz[0] + 1.0, nz[0]
    for i in nz[1:]:
        size += alpha * (y[i] - size)
        gap += alpha * ((i - last) - gap)
        last = i
    return float(size / gap * (1 - alpha / 2 if sba else 1))


ES_GRID = [(a, b, g) for a in (0.1, 0.3, 0.6) for b in (0.0, 0.1) for g in (0.1, 0.3)]


def series_forecasts(monthly: pd.DataFrame, origins, horizons=(1, 2, 3)) -> dict:
    """monthly: months x series. Classical methods fitted on data up to each origin only. {name: {(origin, series, h): value}}."""
    out = {}
    for a in origins:
        hist = monthly.loc[: pd.Period(a, "M")]
        for col in monthly.columns:
            y = hist[col].to_numpy(float)
            preds = {f"exp_smoothing a={al} b={b} g={g}": holt_winters(y, max(horizons), al, b, g) for al, b, g in ES_GRID} if len(y) >= 12 else {}
            for al in (0.05, 0.1, 0.2):
                preds[f"croston a={al}"] = np.full(max(horizons), croston(y, al, False))
                preds[f"sba a={al}"] = np.full(max(horizons), croston(y, al, True))
            preds["historical_mean"] = np.full(max(horizons), y.mean())
            preds["last_value"] = np.full(max(horizons), y[-1])
            for n, v in preds.items():
                for h in horizons:
                    out.setdefault(n, {})[(a, col, h)] = v[h - 1]
    return out


def family_best(cands: dict, y, prefix: str):
    names = [n for n in cands if n.startswith(prefix)]
    return min(names, key=lambda n: np.abs(cands[n] - y).sum())


def revenue_study(t: dict, end) -> dict:
    p = features.build_panel(t, pd.date_range(features.FIRST_ORIGIN, end, freq="ME"), end)
    sp = revenue.labelled(p)
    tr, va, te = sp["train"], sp["validation"], sp["test"]
    both = pd.concat([va, te], ignore_index=True)
    y = both.label_revenue_next3m.to_numpy()
    nv = len(va)
    rs = t["retail_sale"]
    monthly = rs.groupby([rs.sale_date.dt.to_period("M"), "dealer_id"]).retail_usd.sum().unstack(fill_value=0).reindex(pd.period_range("2022-01", end, freq="M"), fill_value=0)
    scale = (monthly.loc[:"2024-12"].rolling(3).sum().diff(12).abs().mean())        # seasonal-naive MAE of 3-month sums, training years only
    cands, seconds = {}, {}
    cands["seasonal_naive"] = both.rev_next3_last_year.to_numpy(float)
    cands["last_3_months"] = both.rev_3m.to_numpy(float)
    cands["trailing_12m_quarter"] = both.rev_12m.to_numpy(float) / 4
    t0 = time.perf_counter()
    classical = series_forecasts(monthly, sorted(both.as_of.unique()))
    for n, d in classical.items():
        if n.startswith(("croston", "sba", "last_value")):
            continue
        cands[n] = np.array([sum(d[(a, c, h)] for h in (1, 2, 3)) for a, c in zip(both.as_of, both.dealer_id)])
    seconds["classical"] = round(time.perf_counter() - t0, 1)
    pre = revenue.pre_fit(tr)
    X, Xb = revenue.matrix(pre, tr), revenue.matrix(pre, both)
    ratio, w, base = tr.label_revenue_next3m.to_numpy() / revenue.base_of(tr), revenue.base_of(tr), revenue.base_of(both)
    imp = SimpleImputer(strategy="median", keep_empty_features=True).fit(X)
    learned = {}
    for leaf in (10, 30):
        learned[f"random_forest leaf={leaf}"] = RandomForestRegressor(n_estimators=200, min_samples_leaf=leaf, max_features=0.5, random_state=SEED, n_jobs=4)
    for d in (2, 3, 4):
        learned[f"xgboost depth={d}"] = xgb.XGBRegressor(objective="reg:absoluteerror", n_estimators=250, learning_rate=0.05, max_depth=d, subsample=0.8, random_state=SEED, n_jobs=4)
    for n_ in (7, 15):
        learned[f"hist_gbm leaves={n_}"] = HistGradientBoostingRegressor(loss="absolute_error", max_leaf_nodes=n_, learning_rate=0.05, max_iter=250, early_stopping=False, random_state=SEED)
    for n, m in learned.items():
        t0 = time.perf_counter()
        m.fit(imp.transform(X), ratio, sample_weight=w)
        seconds[n] = round(time.perf_counter() - t0, 2)
        cands[n] = np.maximum(m.predict(imp.transform(Xb)), 0) * base
    val = {n: c[:nv] for n, c in cands.items()}
    keep = ["seasonal_naive", "last_3_months", "trailing_12m_quarter", "historical_mean",
            *[family_best(val, y[:nv], f) for f in ("exp_smoothing", "random_forest", "xgboost", "hist_gbm")]]
    val_wape = {n: ev.wape(y[:nv], val[n]) for n in keep}
    champion = min(val_wape, key=val_wape.get)
    sc = both.dealer_id.map(scale).to_numpy(float)
    out = {"validation_wape": val_wape, "all_validation_wape": {n: ev.wape(y[:nv], c) for n, c in val.items()}, "champion_validation": champion, "seconds": seconds, "results": {}}
    for n in keep:
        res = (y[:nv] - val[n]) / base[:nv]
        lo, hi = (np.maximum(cands[n] + q * base, 0) for q in np.quantile(res, [0.1, 0.9]))
        out["results"][n] = {s: metrics(d, y[i], cands[n][i], sc[i]) | interval(y[i], lo[i], hi[i])
                             for s, d, i in (("validation", va, slice(0, nv)), ("test", te, slice(nv, None)))}
        if n == champion:
            pred, plo, phi = cands[n], lo, hi
    target = both.target_next3m.to_numpy(float)
    ok = np.isfinite(target) & (target > 0)
    i = slice(nv, None)
    out["target_errors_test"] = {"attainment_mae": float(np.nanmean(np.abs(pred[i] - y[i])[ok[i]] / target[i][ok[i]])),
                                 "projected_shortfall_mae_usd": float(np.mean(np.abs(np.maximum(target - pred, 0) - np.maximum(target - y, 0))[i][ok[i]])),
                                 "projected_shortfall_total_usd": float(np.maximum(target - pred, 0)[i][ok[i]].sum()),
                                 "realized_shortfall_total_usd": float(np.maximum(target - y, 0)[i][ok[i]].sum())}
    frame = te.assign(y=y[nv:], p=pred[nv:], scale=sc[nv:], season=pd.to_datetime(te.as_of).dt.quarter,
                      volume=pd.qcut(te.rev_12m.rank(method="first"), 3, labels=["low volume", "mid volume", "high volume"]))
    out["segments_test"] = [{"segment": seg, "value": str(v), **metrics(g, g.y, g.p, g.scale)} for seg in ("territory_id", "size_band", "season", "volume", "as_of")
                            for v, g in frame.groupby(seg, observed=True)]
    frame.assign(low=plo[nv:], high=phi[nv:])[["dealer_id", "as_of", "y", "p", "low", "high"]].to_parquet(study_dir() / "revenue_test_predictions.parquet", index=False)
    out["chronological_note"] = "one forecast per origin and dealer; windows of consecutive origins overlap, so rows are not independent"
    return out


def demand_study(t: dict, end) -> dict:
    p = demand.panel(t, end)
    sp = {s: p[(p.split == s) & p.units.notna()].reset_index(drop=True) for s in ("train", "validation", "test")}
    tr, va, te = sp["train"], sp["validation"], sp["test"]
    both = pd.concat([va, te], ignore_index=True)
    y, nv = both.units.to_numpy(float), len(va)
    monthly = F.monthly_units(t).reindex(pd.period_range("2022-01", end, freq="M"), fill_value=0)
    scale = monthly.loc[:"2024-12"].diff(12).abs().mean()
    sc = np.array([scale.get((a, b), np.nan) for a, b in zip(both.territory_id, both.product_family)], float)
    cands, seconds = {}, {}
    cands["seasonal_naive"] = both.same_month_last_year.fillna(both.mean_3).to_numpy(float)
    cands["trailing_12m"] = both.mean_12.to_numpy(float)
    t0 = time.perf_counter()
    for n, d in series_forecasts(monthly, sorted(both.as_of.unique())).items():
        cands[n] = np.array([d[(a, (r, f), h)] for a, r, f, h in zip(both.as_of, both.territory_id, both.product_family, both.horizon)])
    seconds["classical"] = round(time.perf_counter() - t0, 1)
    pre = demand.pre_fit(tr)
    X, Xb = pre.transform(tr), pre.transform(both)
    imp = make_pipeline(SimpleImputer(strategy="median", keep_empty_features=True), StandardScaler()).fit(X)
    learned = {}
    for alpha in (0.01, 0.1, 1.0):
        learned[f"poisson_glm alpha={alpha}"] = PoissonRegressor(alpha=alpha, max_iter=1000)
        learned[f"tweedie_glm alpha={alpha}"] = TweedieRegressor(power=1.5, link="log", alpha=alpha, max_iter=1000)
    for leaf in (5, 20):
        learned[f"random_forest leaf={leaf}"] = RandomForestRegressor(n_estimators=200, min_samples_leaf=leaf, max_features=0.5, random_state=SEED, n_jobs=4)
    for obj in ("count:poisson", "reg:absoluteerror", "reg:tweedie"):
        for d in (3, 5):
            learned[f"xgboost {obj} depth={d}"] = xgb.XGBRegressor(objective=obj, n_estimators=300, learning_rate=0.03, max_depth=d, min_child_weight=5, subsample=0.8, random_state=SEED, n_jobs=4)
    for n_ in (7, 31):
        learned[f"hist_gbm leaves={n_}"] = HistGradientBoostingRegressor(loss="poisson", max_leaf_nodes=n_, learning_rate=0.03, max_iter=300, early_stopping=False, random_state=SEED)
    for n, m in learned.items():
        t0 = time.perf_counter()
        m.fit(imp.transform(X), tr.units)
        seconds[n] = round(time.perf_counter() - t0, 2)
        cands[n] = np.maximum(m.predict(imp.transform(Xb)), 0)
    val = {n: c[:nv] for n, c in cands.items()}
    keep = ["seasonal_naive", "trailing_12m", "historical_mean", "last_value",
            *[family_best(val, y[:nv], f) for f in ("exp_smoothing", "croston", "sba", "poisson_glm", "tweedie_glm", "random_forest", "xgboost", "hist_gbm")]]
    val_wape = {n: ev.wape(y[:nv], val[n]) for n in keep}
    champion = min(val_wape, key=val_wape.get)
    out = {"validation_wape": val_wape, "all_validation_wape": {n: ev.wape(y[:nv], c) for n, c in val.items()}, "champion_validation": champion, "seconds": seconds, "results": {}}
    for n in keep:
        res = (y[:nv] - val[n]) / np.sqrt(val[n] + 1)
        q = {h: np.quantile(res[va.horizon == h], [0.1, 0.9]) for h in (1, 2, 3)}
        lo = np.maximum(cands[n] + np.array([q[h][0] for h in both.horizon]) * np.sqrt(cands[n] + 1), 0)
        hi = cands[n] + np.array([q[h][1] for h in both.horizon]) * np.sqrt(cands[n] + 1)
        out["results"][n] = {s: metrics(None, y[i], cands[n][i], sc[i]) | interval(y[i], lo[i], hi[i]) for s, i in (("validation", slice(0, nv)), ("test", slice(nv, None)))}
        if n == champion:
            pred, plo, phi = cands[n], lo, hi
    launches = t["product"].groupby("product_family").launched_on.max()
    frame = te.assign(y=y[nv:], p=pred[nv:], scale=sc[nv:], season=pd.to_datetime(te.as_of).dt.quarter,
                      volume=pd.qcut(te.mean_12.rank(method="first"), 3, labels=["sparse", "mid", "high volume"]),
                      family_with_launch_since_2022=te.product_family.map(launches > pd.Timestamp("2022-01-01")))
    out["segments_test"] = [{"segment": seg, "value": str(v), **metrics(g, g.y, g.p, g.scale)}
                            for seg in ("territory_id", "product_family", "horizon", "season", "volume", "family_with_launch_since_2022") for v, g in frame.groupby(seg, observed=True)]
    frame.assign(low=plo[nv:], high=phi[nv:])[["as_of", "territory_id", "product_family", "horizon", "y", "p", "low", "high"]].to_parquet(study_dir() / "demand_test_predictions.parquet", index=False)
    return out


def sparse_study(t: dict, end) -> dict:
    """Dealer x family monthly units, one month ahead: how sparse it is, and which simple method handles it."""
    rs = t["retail_sale"][["dealer_id", "unit_id", "sale_date"]].merge(t["equipment_unit"][["unit_id", "product_id"]], on="unit_id") \
        .merge(t["product"][["product_id", "product_family"]], on="product_id")
    m = rs.groupby([rs.sale_date.dt.to_period("M"), "dealer_id", "product_family"]).size().unstack([1, 2], fill_value=0).reindex(pd.period_range("2022-01", end, freq="M"), fill_value=0)
    out = {"series": int(m.shape[1]), "zero_share": float((m == 0).to_numpy().mean())}
    for split, months in (("validation", pd.period_range("2025-01", "2025-12", freq="M")), ("test", pd.period_range("2026-01", end, freq="M"))):
        y, preds = [], {"zero": [], "trailing_12m": [], "seasonal_naive": [], "croston a=0.1": [], "sba a=0.1": []}
        for mm in months:
            hist = m.loc[: mm - 1]
            y.append(m.loc[mm].to_numpy(float))
            preds["zero"].append(np.zeros(m.shape[1]))
            preds["trailing_12m"].append(hist.iloc[-12:].mean().to_numpy())
            preds["seasonal_naive"].append(m.loc[mm - 12].to_numpy(float))
            for name, sba in (("croston a=0.1", False), ("sba a=0.1", True)):
                preds[name].append(np.array([croston(hist[c].to_numpy(float), 0.1, sba) for c in m.columns]))
        y = np.concatenate(y)
        out[split] = {n: {"wape": ev.wape(y, np.concatenate(v)), "mae": ev.mae(y, np.concatenate(v)), "rmse": float(np.sqrt(np.mean((np.concatenate(v) - y) ** 2)))}
                      for n, v in preds.items()}
    out["note"] = "MAE and WAPE favour predicting zero on sparse series; RMSE and the aggregate total are the meaningful measures"
    return out


def main():
    tables, info = data.load_tables(candidate_run.preview_root())
    end = info["as_of_date"]
    out = {"revenue": revenue_study(tables, end), "demand": demand_study(tables, end), "dealer_family_sparse": sparse_study(tables, end),
           "units_note": "revenue is dealer RETAIL revenue (net of discount); manufacturer wholesale revenue is never a target",
           "test_status": "previously inspected", "not_run": {"SARIMA": "statsmodels is not in the lock file", "LightGBM": "not in the lock file; hist_gbm is the histogram-boosting stand-in"}}
    (study_dir() / "forecast.json").write_text(json.dumps(out, default=str))
    for k in ("revenue", "demand"):
        print(k, "champion", out[k]["champion_validation"])
        for n, r in out[k]["results"].items():
            print(f"  {n:40s} val {r['validation']['wape']:.3f} test {r['test']['wape']:.3f} rmse {r['test']['rmse']:.0f} mase {r['test']['mase']:.2f} cov {r['test']['coverage_80']:.3f}")
    print(out["dealer_family_sparse"])


if __name__ == "__main__":
    main()
