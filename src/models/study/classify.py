"""Candidate comparison for one classification task: tune inside train, choose on validation, report test once.

    python -m models.study.classify [task ...]

Selection rule (fixed before this study ran; initial test results of earlier models had already been seen, so test numbers
here are PREVIOUSLY INSPECTED, not fresh holdout): the champion is the simplest candidate whose validation PR-AUC is not
significantly below the best (paired cluster bootstrap 95% CI of best minus candidate includes 0 or lies below it).
Simplicity order: rule < logistic < decision tree < random forest < hist gradient boosting < XGBoost.
"""
import json
import pickle
import platform
import sys
import time

import joblib
import numpy as np
import pandas as pd
import shap
import sklearn
import xgboost as xgb
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.tree import DecisionTreeClassifier

from models import candidate_run, data, evaluation as ev
from models.study import metrics as M
from models.study.tasks import TASK_NAMES, spec

SEED = 42
CV_ROWS, FIT_ROWS = 40_000, 200_000
SIMPLICITY = ["rule", "logistic", "tree", "random_forest", "hist_gbm", "xgboost"]
GRIDS = {"logistic": [{"C": c, "class_weight": w} for c in (0.01, 0.1, 1.0) for w in (None, "balanced")],
         "tree": [{"max_depth": d, "min_samples_leaf": m} for d in (3, 5, 8) for m in (50, 200)],
         "random_forest": [{"min_samples_leaf": m, "max_features": f} for m in (10, 100) for f in ("sqrt", 0.3)],
         "hist_gbm": [{"max_leaf_nodes": n, "min_samples_leaf": m} for n in (7, 31) for m in (20, 200)],
         "xgboost": [{"max_depth": d, "min_child_weight": w} for d in (2, 4, 6) for w in (1, 20)]}


def study_dir():
    d = candidate_run.preview_root() / "study"
    d.mkdir(parents=True, exist_ok=True)
    return d


class Model:
    """Preprocessing + estimator fitted on the given training rows only."""

    def __init__(self, family: str, params: dict, numeric: list, categorical: list, train: pd.DataFrame):
        self.family, self.params, self.numeric, self.categorical = family, params, list(numeric), list(categorical)
        steps = [("impute", SimpleImputer(strategy="median", add_indicator=True, keep_empty_features=True))]
        if family == "logistic":
            steps.append(("scale", StandardScaler()))
        self.pre = ColumnTransformer([("num", Pipeline(steps), self.numeric),
                                      ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), self.categorical)]).fit(train)
        X, y = self.pre.transform(train).astype(np.float32), train.y.astype(int).to_numpy()
        if family == "logistic":
            self.clf = LogisticRegression(max_iter=500, **params).fit(X, y)
        elif family == "tree":
            self.clf = DecisionTreeClassifier(random_state=SEED, **params).fit(X, y)
        elif family == "random_forest":
            self.clf = RandomForestClassifier(n_estimators=150, max_samples=min(1.0, 40_000 / len(y)), random_state=SEED, n_jobs=4, **params).fit(X, y)
        elif family == "hist_gbm":
            self.clf = HistGradientBoostingClassifier(learning_rate=0.05, max_iter=250, early_stopping=False, random_state=SEED, **params).fit(X, y)
        else:
            self.clf = xgb.XGBClassifier(n_estimators=250, learning_rate=0.05, subsample=0.8, tree_method="hist", random_state=SEED, n_jobs=4, **params).fit(X, y)

    def score(self, df: pd.DataFrame) -> np.ndarray:
        return self.clf.predict_proba(self.pre.transform(df).astype(np.float32))[:, 1]


def cap(df: pd.DataFrame, n: int) -> pd.DataFrame:
    return df if len(df) <= n else df.sample(n, random_state=SEED)


def time_folds(train: pd.DataFrame, horizon: int, folds: int = 3):
    """Expanding window over origins; training origins whose outcome window reaches the fold's first origin are purged."""
    origins = np.sort(train.as_of.unique())
    out = []
    for block in np.array_split(origins[len(origins) // 2:], min(folds, len(origins) - len(origins) // 2)):
        start = pd.Timestamp(block[0])
        fit = train[train.as_of + pd.offsets.MonthEnd(horizon) <= start]
        if len(fit) and fit.y.nunique() == 2:
            out.append((fit, train[train.as_of.isin(block)]))
    return out


def tune(family, numeric, categorical, train, horizon):
    trials = []
    folds = [(cap(a, CV_ROWS), cap(b, CV_ROWS)) for a, b in time_folds(train, horizon)]
    for params in GRIDS[family]:
        t0 = time.perf_counter()
        ap = [average_precision_score(b.y, Model(family, params, numeric, categorical, a).score(b)) for a, b in folds]
        trials.append({"params": params, "cv_pr_auc": float(np.mean(ap)), "cv_sd": float(np.std(ap)), "folds": len(ap), "seconds": round(time.perf_counter() - t0, 2)})
    return max(trials, key=lambda r: r["cv_pr_auc"])["params"], trials


def calibrators(s, y):
    platt = ev.fit_platt(logit(s), y)
    iso = IsotonicRegression(y_min=0, y_max=1, out_of_bounds="clip").fit(s, y)
    return {"raw": lambda x: np.clip(x, 0, 1), "platt": lambda x: platt(logit(x)), "isotonic": iso.predict}


def logit(s):
    s = np.asarray(s, float)
    if s.min() < 0 or s.max() > 1:
        return s                      # a rule score is not a probability: Platt is fitted on the score itself
    s = np.clip(s, 1e-6, 1 - 1e-6)
    return np.log(s / (1 - s))


def choose_calibration(va: pd.DataFrame, s: np.ndarray, cluster: str, is_rule: bool):
    """Out-of-fold on validation (by origin, or by entity when there is one origin), by log loss; refitted on all validation."""
    fold = va.as_of.rank(method="dense").astype(int).to_numpy() % 2 if va.as_of.nunique() > 1 else \
        (pd.util.hash_pandas_object(va[cluster], index=False) % 2).to_numpy()
    y = va.y.astype(int).to_numpy()
    names = ["platt"] if is_rule else ["raw", "platt", "isotonic"]
    oof = {n: np.zeros(len(va)) for n in names}
    for f in (0, 1):
        if len(np.unique(y[fold != f])) < 2:
            continue
        c = calibrators(s[fold != f], y[fold != f])
        for n in names:
            oof[n][fold == f] = c[n](s[fold == f])
    table = {n: M.probability_metrics(y, p) for n, p in oof.items()}
    best = min(table, key=lambda n: table[n]["log_loss"])
    return best, calibrators(s, y)[best], table


def thresholds(y, p, k_share: float) -> dict:
    grid = np.unique(np.quantile(p, np.linspace(0, 0.999, 200)))
    rows = [M.threshold_metrics(y, p, t) for t in grid]
    pos = max(int(np.sum(y)), 1)
    out = {"f1_optimal": max(rows, key=lambda r: r["f1"]), "f2_optimal": max(rows, key=lambda r: r["f2"])}
    for c in (1, 3, 5):   # assumed cost of a missed case relative to a wasted review
        out[f"min_cost_fn{c}_fp1"] = min(rows, key=lambda r: c * r["fn"] + r["fp"])
    out["review_capacity"] = M.threshold_metrics(y, p, np.quantile(p, 1 - min(k_share, 1.0)))
    curve = [{"threshold": r["threshold"], "precision": r["precision"], "recall": r["recall"], "flagged_share": r["flagged_share"],
              "net_benefit": (r["tp"] - r["fp"] * r["threshold"] / (1 - min(r["threshold"], 0.999))) / len(y),
              "net_benefit_flag_all": pos / len(y) - (1 - pos / len(y)) * r["threshold"] / (1 - min(r["threshold"], 0.999))} for r in rows[::4]]
    return {"chosen": out, "curve": curve}


def shap_values(model: Model, X: np.ndarray, background: np.ndarray):
    """Contributions on the model's own additive scale (log-odds; random forest and tree: probability)."""
    if model.family == "logistic":
        coef, mu = model.clf.coef_[0], background.mean(axis=0)
        return (X - mu) * coef, float(model.clf.intercept_[0] + mu @ coef), model.clf.decision_function(X)
    if model.family == "xgboost":
        c = model.clf.get_booster().predict(xgb.DMatrix(X), pred_contribs=True)
        return c[:, :-1], float(c[0, -1]), model.clf.predict(X, output_margin=True)
    e = shap.TreeExplainer(model.clf)
    v, base = e.shap_values(X, check_additivity=False), e.expected_value
    if model.family in ("random_forest", "tree"):
        v = v[1] if isinstance(v, list) else v[..., 1]
        return v, float(np.ravel(base)[-1]), model.clf.predict_proba(X)[:, 1]
    return v, float(np.ravel(base)[0]), model.clf.decision_function(X)


def contributions(model, rows: pd.DataFrame, background: pd.DataFrame) -> tuple[pd.DataFrame, float, str]:
    """(contributions per row by source feature, base value, scale). The same code serves stored and on-demand explanations."""
    X = model.pre.transform(rows).astype(np.float32)
    v, base, _ = shap_values(model, X, model.pre.transform(background).astype(np.float32))
    names = np.array([raw_name(n, model.categorical) for n in model.pre.get_feature_names_out()])
    g = pd.DataFrame(v).T.groupby(names, sort=False).sum().T
    return g, base, "probability" if model.family in ("tree", "random_forest") else "log-odds"


def explanation_rows(g: pd.DataFrame, i: int, row: pd.Series, base: float, scale: str, key: str) -> list[dict]:
    c = g.iloc[i]
    lead = c.abs().sort_values(ascending=False).index[:5]
    out = [{"record_key": key, "rank": j, "feature": f, "value": str(row[f]), "contribution": float(c[f]), "scale": scale} for j, f in enumerate(lead, 1)]
    return out + [{"record_key": key, "rank": 6, "feature": "(all other features)", "value": None, "contribution": float(c.drop(lead).sum()), "scale": scale},
                  {"record_key": key, "rank": 7, "feature": "(base value)", "value": None, "contribution": base, "scale": scale}]


def raw_name(design: str, categorical: list) -> str:
    prefix, _, rest = design.partition("__")
    if prefix == "cat":
        return next(c for c in categorical if rest.startswith(c))
    return rest.replace("missingindicator_", "")


def explain(model: Model, va: pd.DataFrame, te: pd.DataFrame, p_te: np.ndarray, id_cols: list) -> dict:
    rng = np.random.default_rng(SEED)
    sample = cap(va, 4000).reset_index(drop=True)
    base_ap = average_precision_score(sample.y, model.score(sample))
    perm = {}
    for c in model.numeric + model.categorical:
        drops = []
        for _ in range(3):
            x = sample.copy()
            x[c] = x[c].to_numpy()[rng.permutation(len(x))]
            drops.append(base_ap - average_precision_score(x.y, model.score(x)))
        perm[c] = [float(np.mean(drops)), float(np.std(drops))]
    perm = dict(sorted(perm.items(), key=lambda kv: -kv[1][0])[:15])

    te = te.reset_index(drop=True)
    thr = float(np.quantile(p_te, 1 - max(te.y.mean(), 0.001)))
    y, order = te.y.to_numpy(), np.argsort(-p_te, kind="stable")
    cases = {"correct alert (true positive)": next((i for i in order if y[i] == 1), None), "false alert (false positive)": next((i for i in order if y[i] == 0), None),
             "missed case (false negative)": next((i for i in order[::-1] if y[i] == 1), None), "correct dismissal (true negative)": next((i for i in order[::-1] if y[i] == 0), None),
             "highest priority": order[0], "lowest priority": order[-1]}
    cases = {k: int(v) for k, v in cases.items() if v is not None}
    idx = np.concatenate([rng.choice(len(te), min(600, len(te)), replace=False), list(cases.values())])
    X = model.pre.transform(te.iloc[idx]).astype(np.float32)
    bg = model.pre.transform(cap(va, 500)).astype(np.float32)
    v, base, margin = shap_values(model, X, bg)
    names = [raw_name(n, model.categorical) for n in model.pre.get_feature_names_out()]
    g = pd.DataFrame(v).T.groupby(np.array(names), sort=False).sum().T.reset_index(drop=True)
    imp = g.abs().mean().sort_values(ascending=False)
    top = list(imp.index[:10])
    n = len(idx) - len(cases)
    vals = {c: pd.to_numeric(te.iloc[idx[:n]][c], errors="coerce") for c in top}
    local = []
    for j, (label, i) in enumerate(cases.items()):
        row = g.iloc[n + j]
        lead = row.abs().sort_values(ascending=False).index[:6]
        local.append({"case": label, "id": {c: str(te[c].iloc[i]) for c in id_cols}, "probability": float(p_te[i]), "actual": int(y[i]), "base": base,
                      "contributions": {c: float(row[c]) for c in lead}, "other": float(row.drop(lead).sum())})
    corr = te[model.numeric].apply(pd.to_numeric, errors="coerce").corr().abs()
    pairs = corr.where(np.triu(np.ones(corr.shape, bool), 1)).stack().sort_values(ascending=False)
    return {"permutation_importance_validation": perm, "shap_mean_abs": {k: float(x) for k, x in imp.head(15).items()},
            "beeswarm": {c: {"shap": g[c].iloc[:n].round(5).tolist(), "value_pct": vals[c].rank(pct=True).fillna(0.5).round(3).tolist(),
                             "value": vals[c].round(3).where(vals[c].notna(), None).tolist()} for c in top},
            "local_cases": local, "additivity_max_error": float(np.max(np.abs(base + v.sum(axis=1) - margin))),
            "highly_correlated_pairs": [{"a": a, "b": b, "abs_corr": float(x)} for (a, b), x in pairs.head(8).items() if x > 0.8],
            "scale": "probability" if model.family in ("tree", "random_forest") else "log-odds"}


def run_task(name: str, tables: dict, data_end) -> dict:
    s, t0 = spec(name), time.perf_counter()
    p = s["panel"](tables, data_end)
    p["as_of"] = pd.to_datetime(p.as_of)
    num, cat, cluster = s["numeric"], s["categorical"], s["cluster"]
    sp = {k: p[(p.split == k) & p.y.notna()].reset_index(drop=True) for k in ("train", "validation", "test")}
    tr, va, te = sp["train"], sp["validation"], sp["test"]
    fit_rows = cap(tr, FIT_ROWS)
    print(name, "panel", {k: len(v) for k, v in sp.items()}, round(time.perf_counter() - t0, 1), flush=True)

    scorers, info, models = {}, {}, {}
    scorers["dummy: training prevalence"] = lambda d: np.full(len(d), tr.y.mean())
    for n, f in s["rules"].items():
        scorers[n] = lambda d, f=f: np.asarray(f(d, tr), float)
    for family in GRIDS:
        params, trials = tune(family, num, cat, tr, s["horizon"])
        t1 = time.perf_counter()
        m = Model(family, params, num, cat, fit_rows)
        fit_s = time.perf_counter() - t1
        t1 = time.perf_counter()
        m.score(cap(va, 10_000))
        info[family] = {"family": family, "params": params, "trials": trials, "fit_seconds": round(fit_s, 2),
                        "inference_ms_per_1000_rows": round((time.perf_counter() - t1) * 1000 / min(len(va), 10_000) * 1000, 2),
                        "artifact_bytes": len(pickle.dumps((m.pre, m.clf))), "train_pr_auc": float(average_precision_score(cap(tr, CV_ROWS).y, m.score(cap(tr, CV_ROWS))))}
        models[family], scorers[family] = m, m.score
        print(name, family, params, round(fit_s, 1), flush=True)

    family_of = lambda n: "rule" if n.startswith(("rule", "random ", "dummy")) or n == "random" else n  # noqa: E731
    val = {n: f(va) for n, f in scorers.items()}
    val_ap = {n: float(average_precision_score(va.y, x)) for n, x in val.items()}
    best = max(val_ap, key=val_ap.get)
    frame = pd.DataFrame({"dealer_id": va[cluster].to_numpy(), "y": va.y.to_numpy()} | {n: x for n, x in val.items()})
    gap = {}
    for n in val_ap:
        if n != best and not n.startswith("dummy"):
            gap[n] = ev.cluster_bootstrap(frame[["dealer_id", "y", best, n]].set_axis(["dealer_id", "y", "b", "c"], axis=1),
                                          lambda d: average_precision_score(d.y, d.b) - average_precision_score(d.y, d.c), n=200, seed=SEED)
    close = [best] + [n for n, g in gap.items() if g["lo"] <= 0]
    order = lambda n: (SIMPLICITY.index(family_of(n)), -val_ap[n])  # noqa: E731
    champion = min(close, key=order)
    challenger = max((n for n in val_ap if n != champion and not n.startswith("dummy")), key=val_ap.get)

    calibration, probs, ths = {}, {}, {}
    for n, f in scorers.items():
        if n.startswith("dummy"):
            continue
        how, cal, table = choose_calibration(va, val[n], cluster, family_of(n) == "rule")
        calibration[n] = {"chosen": how, "out_of_fold_validation": table}
        probs[n] = (how, cal)
    probs["dummy: training prevalence"] = ("raw", lambda x: x)
    origin_rows = va.groupby("as_of").size().mean()
    for n in (champion, challenger):
        ths[n] = thresholds(va.y.to_numpy(), probs[n][1](val[n]), s["k"] / origin_rows)

    results, preds, curve = {}, {"as_of": te.as_of, "y": te.y, cluster: te[cluster]}, {}
    value = s["value"] if s["value"] in te else None
    for n, f in scorers.items():
        sc = f(te)
        pr = probs[n][1](sc)
        rk = pd.DataFrame({"as_of": te.as_of, "y": te.y, "s": sc} | ({value: te[value]} if value else {}))
        results[n] = {"validation_pr_auc": val_ap[n], "test": M.scores_only(te.y, sc) | M.probability_metrics(te.y.to_numpy(), pr),
                      "test_raw_probability": M.probability_metrics(te.y.to_numpy(), sc) if family_of(n) != "rule" else None,
                      "ranking": M.ranking(rk, s["ks"], value), "validation_ranking": M.ranking(pd.DataFrame({"as_of": va.as_of, "y": va.y, "s": val[n]}), s["ks"])}
        if not n.startswith("dummy"):
            preds[n] = pr
        if n in (champion, challenger) or family_of(n) == "rule":
            curve[n] = M.curves(te.y, sc) | {"gains": M.gains(te.y, sc), "reliability": M.reliability(te.y.to_numpy(), pr)}
    at_threshold = {n: {k: M.threshold_metrics(te.y, probs[n][1](scorers[n](te)), v["threshold"]) for k, v in ths[n]["chosen"].items()} for n in ths}

    boot = pd.DataFrame({"dealer_id": te[cluster], "as_of": te.as_of, "y": te.y, "c": scorers[champion](te), "h": scorers[challenger](te)})
    ci = {"champion_pr_auc": ev.cluster_bootstrap(boot, lambda d: average_precision_score(d.y, d.c), n=200, seed=SEED),
          "champion_minus_challenger_pr_auc": ev.cluster_bootstrap(boot, lambda d: average_precision_score(d.y, d.c) - average_precision_score(d.y, d.h), n=200, seed=SEED),
          "champion_precision_at_k": ev.cluster_bootstrap(boot, lambda d: M.ranking(d.rename(columns={"c": "s"}), [s["k"]])[str(s["k"])]["precision"], n=100, seed=SEED)}

    # stability by period and subgroups, champion only
    pc = probs[champion][1](scorers[champion](te))
    segments = []
    for seg in ["as_of", *s["segments"]]:
        for v, i in te.groupby(seg).indices.items():
            y, sc = te.y.to_numpy()[i], boot.c.to_numpy()[i]
            row = {"segment": seg, "value": str(v.date() if seg == "as_of" else v), "n": int(len(i)), "positives": int(y.sum()), "prevalence": float(y.mean())}
            if 0 < y.sum() < len(y):
                row |= M.scores_only(y, sc) | {"ece": M.ece(y, pc[i]), "mean_predicted": float(pc[i].mean())}
            segments.append(row)

    ablation_family = champion if champion in GRIDS else max(GRIDS, key=lambda f: val_ap[f])
    ablation_rows = cap(tr, CV_ROWS * 2)
    def refit(drop_keep):
        n_, c_ = [c for c in num if c in drop_keep], [c for c in cat if c in drop_keep]
        m = Model(ablation_family, info[ablation_family]["params"], n_, c_ or cat[:1], ablation_rows)
        return float(average_precision_score(va.y, m.score(va)))
    everything = set(num) | set(cat)
    ungrouped = everything - {c for g in s["groups"].values() for c in g}
    cumulative, keep = {}, set()
    for g, cols in s["groups"].items():
        keep |= set(cols) & everything
        if keep & set(num):
            cumulative[f"up to {g}"] = refit(keep)
    ablation = {"family": ablation_family, "split": "validation", "all_features": refit(everything), "cumulative": cumulative,
                "leave_one_out": {g: refit(everything - set(cols)) for g, cols in s["groups"].items()}, "ungrouped_features": sorted(ungrouped),
                "F6 public macro": "blocked: no eligible public observations in the approved candidate"}

    fracs = []
    for f in (0.1, 0.3, 1.0):
        part = tr[pd.util.hash_pandas_object(tr[cluster], index=False) % 100 < f * 100]
        m = Model(ablation_family, info[ablation_family]["params"], num, cat, cap(part, FIT_ROWS))
        fracs.append({"train_rows": int(len(part)), "train_pr_auc": float(average_precision_score(cap(part, CV_ROWS).y, m.score(cap(part, CV_ROWS)))),
                      "validation_pr_auc": float(average_precision_score(va.y, m.score(va)))})

    explain_family = champion if champion in GRIDS else ablation_family
    ids = [c for c in dict.fromkeys([cluster, "as_of"])]
    explanation = {"model": explain_family, "note": None if explain_family == champion else "champion is a rule (explained by its own formula); this explains the best learned model"}
    explanation |= explain(models[explain_family], va, te, probs[explain_family][1](scorers[explain_family](te)), ids)

    profile = {"rows": {k: int(len(v)) for k, v in sp.items()}, "positives": {k: int(v.y.sum()) for k, v in sp.items()},
               "prevalence": {k: float(v.y.mean()) for k, v in sp.items()}, "entities": {k: int(v[cluster].nunique()) for k, v in sp.items()},
               "origins": {k: int(v.as_of.nunique()) for k, v in sp.items()}, "cluster": cluster,
               "missing_share_train": {c: float(tr[c].isna().mean()) for c in num if tr[c].isna().any()},
               "skew_train": {c: float(pd.to_numeric(tr[c], errors="coerce").skew()) for c in num},
               "outlier_share_train_beyond_5_mad": {c: float(((x - x.median()).abs() > 5 * (x - x.median()).abs().median()).mean())
                                                    for c in num for x in [pd.to_numeric(tr[c], errors="coerce")] if (x - x.median()).abs().median() > 0},
               "cardinality": {c: int(tr[c].nunique()) for c in cat},
               "rows_per_entity_train": float(len(tr) / tr[cluster].nunique())}
    out = {"task": name, "horizon_months": s["horizon"], "review_capacity_k": s["k"], "profile": profile, "champion": champion, "challenger": challenger,
           "best_validation": best, "validation_gap_vs_best": gap, "models": info, "calibration": calibration, "results": results, "thresholds_validation": ths,
           "test_at_validation_thresholds": at_threshold, "curves": curve, "confidence_intervals_test": ci, "segments_test": segments, "ablation": ablation,
           "learning_curve": fracs, "explainability": explanation, "test_status": "previously inspected", "seconds": round(time.perf_counter() - t0, 1),
           "environment": {"python": platform.python_version(), "machine": platform.machine(), "sklearn": sklearn.__version__, "xgboost": xgb.__version__, "shap": shap.__version__}}
    d = study_dir()
    (d / f"{name}.json").write_text(json.dumps(out, default=str))
    pd.DataFrame(preds).to_parquet(d / f"{name}_test_predictions.parquet", index=False)
    saved = {"champion": champion, "challenger": challenger, "calibration": {n: probs[n][0] for n in (champion, challenger)},
             "models": {n: models[n] for n in (champion, challenger) if n in models}}
    joblib.dump(saved, d / f"{name}_models.joblib", compress=3)
    print(name, "champion", champion, "challenger", challenger, "val", round(val_ap[champion], 4), "test", round(results[champion]["test"]["pr_auc"], 4), out["seconds"], flush=True)
    return out


def main(argv=None):
    names = (argv if argv is not None else sys.argv[1:]) or TASK_NAMES
    tables, info = data.load_tables(candidate_run.preview_root())
    for n in names:
        run_task(n, tables, info["as_of_date"])


if __name__ == "__main__":
    from models.study.classify import main as _main   # pickle must see models.study.classify.Model, not __main__.Model
    _main()
