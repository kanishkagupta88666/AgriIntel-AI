"""Territory x product-family monthly demand (units), horizons 1 to 3: seasonal naive and trailing means vs XGBoost.

Selection on validation WAPE only; test evaluated once. 80% intervals are empirical validation residuals per horizon,
scaled by sqrt(forecast + 1). All data is SYNTHETIC.
"""
import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder

from models import evaluation as ev
from pipelines.features import demand as F
from validation.leakage import assign_split

SEED = 42
FIRST_ORIGIN = pd.Timestamp("2022-12-31")
GRID = [(obj, d) for obj in ("count:poisson", "reg:absoluteerror") for d in (3, 4, 6)]
BASELINES = {"seasonal_naive": "same_month_last_year", "trailing_3m": "mean_3", "trailing_12m": "mean_12"}


def panel(t: dict, data_end) -> pd.DataFrame:
    rows = pd.concat([F.build_demand_features(t, a) for a in pd.date_range(FIRST_ORIGIN, data_end, freq="ME")], ignore_index=True)
    rows["units"] = F.labels(t, rows, data_end)
    rows["split"] = "purged"
    for h in F.HORIZONS:
        m = rows.horizon == h
        rows.loc[m, "split"] = assign_split(rows.as_of[m], h, data_end=data_end).to_numpy()
    return rows


def pre_fit(df):
    return ColumnTransformer([("num", "passthrough", F.NUMERIC), ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), F.CATEGORICAL)]).fit(df)


def fit(train, valid, objective, depth):
    pre = pre_fit(train)
    m = xgb.XGBRegressor(objective=objective, tree_method="hist", n_estimators=600, learning_rate=0.03, max_depth=depth, min_child_weight=5,
                         subsample=0.8, eval_metric="mae", early_stopping_rounds=40, random_state=SEED, n_jobs=4)
    m.fit(pre.transform(train), train.units, eval_set=[(pre.transform(valid), valid.units)], verbose=False)
    return pre, m


def predict(obj: dict, df: pd.DataFrame) -> np.ndarray:
    if obj["system"] == "xgboost":
        return np.maximum(obj["model"].predict(obj["pre"].transform(df)), 0.0)
    return df[BASELINES[obj["system"]]].fillna(df.mean_3).to_numpy(float)


def interval(obj: dict, df: pd.DataFrame, point: np.ndarray):
    lo = np.array([obj["quantiles"][str(h)][0] for h in df.horizon])
    hi = np.array([obj["quantiles"][str(h)][1] for h in df.horizon])
    s = np.sqrt(point + 1)
    return np.maximum(point + lo * s, 0), np.maximum(point + hi * s, 0)


def metrics(df, point, lo=None, hi=None) -> dict:
    y = df.units.to_numpy()
    out = {"n": int(len(df)), "actual_units": float(y.sum()), "wape": ev.wape(y, point), "mae_units": ev.mae(y, point), "bias": ev.bias(y, point)}
    if lo is not None:
        out["coverage_80"] = float(np.mean((y >= lo) & (y <= hi)))
    return out


def train_and_evaluate(p: pd.DataFrame, bootstrap: int = 1000) -> tuple[dict, dict]:
    sp = {s: p[(p.split == s) & p.units.notna()].reset_index(drop=True) for s in ("train", "validation", "test")}
    tr, va, te = sp["train"], sp["validation"], sp["test"]
    cand = {}
    for obj, d in GRID:
        pre, m = fit(tr, va, obj, d)
        cand[f"xgboost {obj} depth={d}"] = (pre, m, ev.wape(va.units, np.maximum(m.predict(pre.transform(va)), 0)))
    best = min(cand, key=lambda n: cand[n][2])
    pre, m, _ = cand[best]
    systems = {n: {"system": n} for n in BASELINES} | {"xgboost": {"system": "xgboost", "pre": pre, "model": m}}
    base = min(BASELINES, key=lambda n: ev.wape(va.units, predict(systems[n], va)))
    vb = pd.DataFrame({"dealer_id": va.territory_id + "|" + va.product_family, "y": va.units, "b": predict(systems[base], va), "x": predict(systems["xgboost"], va)})
    gain = ev.cluster_bootstrap(vb, lambda d: ev.wape(d.y, d.b) - ev.wape(d.y, d.x), n=bootstrap, seed=SEED)
    chosen = "xgboost" if gain["lo"] > 0 else base
    obj = systems[chosen]
    res = (va.units.to_numpy() - predict(obj, va)) / np.sqrt(predict(obj, va) + 1)
    obj = obj | {"quantiles": {str(h): [float(x) for x in np.quantile(res[va.horizon == h], [0.1, 0.9])] for h in F.HORIZONS}, "name": chosen}
    report = {"splits": {s: {"rows": len(d), "origins": int(d.as_of.nunique()), "series": int(d.groupby(F.KEYS[:2]).ngroups)} for s, d in sp.items()},
              "candidates_validation_wape": {n: float(c[2]) for n, c in cand.items()} | {n: float(ev.wape(va.units, predict(systems[n], va))) for n in BASELINES},
              "best_baseline_on_validation": base, "validation_wape_gain_over_best_baseline": gain, "chosen": chosen,
              "rule": "XGBoost only if the series-cluster bootstrap 95% CI of its validation WAPE gain over the best baseline excludes 0",
              "split_metrics": {}, "test_by_horizon": {}, "test_by_family": {}}
    for s, d in (("validation", va), ("test", te)):
        report["split_metrics"][s] = {n: metrics(d, predict(o, d)) for n, o in systems.items()}
        pt = predict(obj, d)
        report["split_metrics"][s]["chosen"] = metrics(d, pt, *interval(obj, d, pt))
    for h, d in te.groupby("horizon"):
        pt = predict(obj, d)
        report["test_by_horizon"][int(h)] = metrics(d, pt, *interval(obj, d, pt)) | {"seasonal_naive_wape": ev.wape(d.units, predict(systems["seasonal_naive"], d))}
    for fam, d in te.groupby("product_family"):
        report["test_by_family"][fam] = {"wape": ev.wape(d.units, predict(obj, d)), "seasonal_naive_wape": ev.wape(d.units, predict(systems["seasonal_naive"], d))}
    return obj, report
