"""Dealer 3-month target-miss risk: baselines, logistic regression, XGBoost (ML_METHODOLOGY section 2).

Protocol: fit on train; choose hyperparameters and the model family on validation; fit the Platt calibrator and the
decision threshold on validation; evaluate on the test split once. All data is SYNTHETIC: scores show the pipeline
works, they are not external business validation.
"""
import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from models import evaluation as ev
from models.features import CATEGORICAL, NUMERIC

SEED = 42
LOGISTIC_C = (0.01, 0.1, 1.0, 10.0)
XGB_GRID = [(d, w) for d in (2, 3, 4) for w in (1, 5)]


def labelled(panel: pd.DataFrame) -> dict:
    ok = panel[panel.label_miss_3m.notna()]
    return {s: ok[ok.split == s].reset_index(drop=True) for s in ("train", "validation", "test")}


def design_logistic() -> ColumnTransformer:
    num = Pipeline([("impute", SimpleImputer(strategy="median", add_indicator=True, keep_empty_features=True)), ("scale", StandardScaler())])
    return ColumnTransformer([("num", num, NUMERIC), ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CATEGORICAL)])


def design_trees() -> ColumnTransformer:
    return ColumnTransformer([("num", "passthrough", NUMERIC),
                              ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CATEGORICAL)])


def fit_logistic(train: pd.DataFrame, C: float):
    pre = design_logistic().fit(train)
    clf = LogisticRegression(C=C, max_iter=2000, solver="lbfgs").fit(pre.transform(train), train.label_miss_3m.astype(int))
    return pre, clf


def fit_xgb(train: pd.DataFrame, valid: pd.DataFrame, depth: int, mcw: int):
    pre = design_trees().fit(train)
    clf = xgb.XGBClassifier(objective="binary:logistic", tree_method="hist", n_estimators=500, learning_rate=0.05,
                            max_depth=depth, min_child_weight=mcw, subsample=0.8, eval_metric="logloss",
                            early_stopping_rounds=30, random_state=SEED, n_jobs=4)
    clf.fit(pre.transform(train), train.label_miss_3m.astype(int),
            eval_set=[(pre.transform(valid), valid.label_miss_3m.astype(int))], verbose=False)
    return pre, clf


def margin(kind: str, pre, clf, df: pd.DataFrame) -> np.ndarray:
    """Raw log-odds. Calibration is monotone, so ranking and SHAP use this."""
    X = pre.transform(df)
    return clf.decision_function(X) if kind == "logistic" else clf.predict(X, output_margin=True)


def baseline_scores(name: str, df: pd.DataFrame, train_prevalence: float) -> np.ndarray:
    if name == "majority":                 # always predict "miss"
        return np.ones(len(df))
    if name == "prevalence":               # the training miss rate for every row
        return np.full(len(df), train_prevalence)
    col = {"rule_seasonal_naive": "seasonal_naive_attainment", "rule_trailing_attainment": "attain_3m"}[name]
    return (1.0 - df[col]).fillna(1.0 - df[col].median() if df[col].notna().any() else 0.0).to_numpy()


BASELINES = ("majority", "prevalence", "rule_seasonal_naive", "rule_trailing_attainment")
RULE_THRESHOLD = {"majority": 0.5, "prevalence": None, "rule_seasonal_naive": 0.0, "rule_trailing_attainment": 0.0}


def _best_f1_threshold(y, p) -> float:
    grid = np.unique(np.round(p, 4))
    f1 = []
    for t in grid:
        fl = p >= t
        tp = (fl & (y == 1)).sum()
        pr, rc = tp / max(fl.sum(), 1), tp / max(y.sum(), 1)
        f1.append(0 if pr + rc == 0 else 2 * pr * rc / (pr + rc))
    return float(grid[int(np.argmax(f1))])


def train_and_evaluate(panel: pd.DataFrame, bootstrap: int = 1000) -> dict:
    """Fit, select on validation, evaluate on test once. Returns fitted objects and a JSON-able report."""
    sp = labelled(panel)
    tr, va, te = sp["train"], sp["validation"], sp["test"]
    ytr, yva, yte = (d.label_miss_3m.astype(int).to_numpy() for d in (tr, va, te))
    prev = float(ytr.mean())

    cand = {}
    for C in LOGISTIC_C:
        pre, clf = fit_logistic(tr, C)
        cand[f"logistic C={C}"] = ("logistic", pre, clf, {"C": C},
                                   average_precision_score(yva, margin("logistic", pre, clf, va)))
    for d, w in XGB_GRID:
        pre, clf = fit_xgb(tr, va, d, w)
        cand[f"xgboost depth={d} mcw={w}"] = ("xgboost", pre, clf, {"max_depth": d, "min_child_weight": w,
                                                                       "n_trees": int(clf.best_iteration) + 1},
                                              average_precision_score(yva, margin("xgboost", pre, clf, va)))
    best = {}
    for kind in ("logistic", "xgboost"):
        name = max((n for n, c in cand.items() if c[0] == kind), key=lambda n: cand[n][4])
        k, pre, clf, hp, vpr = cand[name]
        m_va = margin(k, pre, clf, va)
        cal = ev.fit_platt(m_va, yva)
        thr = _best_f1_threshold(yva, cal(m_va))
        best[kind] = {"name": name, "pre": pre, "clf": clf, "hyper": hp, "val_pr_auc": float(vpr), "cal": cal, "threshold": thr}

    # model family chosen on validation: XGBoost only if it beats logistic with a paired bootstrap CI above 0
    mv = pd.DataFrame({"dealer_id": va.dealer_id, "y": yva,
                       "lr": margin("logistic", best["logistic"]["pre"], best["logistic"]["clf"], va),
                       "xg": margin("xgboost", best["xgboost"]["pre"], best["xgboost"]["clf"], va)})
    diff = ev.cluster_bootstrap(mv, lambda d: average_precision_score(d.y, d.xg) - average_precision_score(d.y, d.lr),
                                n=bootstrap, seed=SEED)
    chosen = "xgboost" if diff["lo"] > 0 else "logistic"

    def scores(df, kind):
        b = best[kind]
        m = margin(kind, b["pre"], b["clf"], df)
        return m, b["cal"](m)

    report = {"splits": {s: {"rows": len(d), "positives": int(d.label_miss_3m.sum()), "prevalence": float(d.label_miss_3m.mean()),
                             "origins": int(d.as_of.nunique()), "dealers": int(d.dealer_id.nunique())}
                         for s, d in sp.items()},
              "train_prevalence": prev, "candidates": {n: {"validation_pr_auc": float(c[4]), "hyper": c[3]} for n, c in cand.items()},
              "selected": {k: {"name": v["name"], "hyper": v["hyper"], "validation_pr_auc": v["val_pr_auc"],
                               "threshold": v["threshold"], "platt_a": v["cal"].a, "platt_b": v["cal"].b} for k, v in best.items()},
              "validation_paired_pr_auc_diff_xgboost_minus_logistic": diff, "chosen_family": chosen,
              "chosen_rule": "XGBoost only if the dealer-cluster bootstrap 95% CI of its validation PR-AUC gain over logistic excludes 0; otherwise the simpler logistic model",
              "split_metrics": {}, "by_year": [], "by_segment": [], "calibration": {}, "bootstrap": {}}

    systems = {n: None for n in BASELINES} | {"logistic": "logistic", "xgboost": "xgboost"}

    def sys_scores(name, df):
        if name in BASELINES:
            s = baseline_scores(name, df, prev)
            return s, s
        m, p = scores(df, name)
        return m, p

    def metrics_for(name, df, thr_override=None):
        y = df.label_miss_3m.astype(int).to_numpy()
        m, p = sys_scores(name, df)
        if name in BASELINES:
            thr = RULE_THRESHOLD[name] if RULE_THRESHOLD[name] is not None else 0.5
            prob = p if name in ("majority", "prevalence") else _platt_prob(name, va, df, prev)
        else:
            thr, prob = best[name]["threshold"], p
        out = ev.classification_metrics(y, m if name not in BASELINES else p, thr if name not in BASELINES else thr)
        out["brier"] = float(np.mean((prob - y) ** 2))
        d = df.assign(_y=y, _s=m if name not in BASELINES else p)
        out["precision_at_10"] = ev.precision_at_k(d, "_y", "_s", "as_of", k=10)
        out["lift_at_10"] = out["precision_at_10"] / out["prevalence"] if out["prevalence"] else float("nan")
        return out

    for split, df in (("validation", va), ("test", te)):
        report["split_metrics"][split] = {n: metrics_for(n, df) for n in systems}
    for kind in ("logistic", "xgboost"):
        _, p = scores(te, kind)
        report["calibration"][kind] = ev.calibration_table(yte, p, bins=10).round(4).to_dict("records")

    # by year (all labelled rows) and test-set dealer segments
    allr = pd.concat([tr.assign(role="train (in-sample)"), va.assign(role="validation"), te.assign(role="test")], ignore_index=True)
    allr["year"] = pd.to_datetime(allr.as_of).dt.year
    for (year, role), df in allr.groupby(["year", "role"]):
        row = {"year_of_origin": int(year), "role": role, "rows": len(df), "actual_prevalence": float(df.label_miss_3m.mean())}
        for n in systems:
            m = metrics_for(n, df.reset_index(drop=True))
            row[n] = {"pr_auc": m["pr_auc"], "roc_auc": m["roc_auc"], "precision_at_10": m["precision_at_10"]}
        report["by_year"].append(row)
    for seg in ("size_band", "territory_id"):
        for val, df in te.groupby(seg):
            row = {"segment": seg, "value": str(val), "rows": len(df), "actual_prevalence": float(df.label_miss_3m.mean())}
            for n in ("logistic", "xgboost", "rule_seasonal_naive"):
                m = metrics_for(n, df.reset_index(drop=True))
                row[n] = {"pr_auc": m["pr_auc"], "roc_auc": m["roc_auc"]}
            report["by_segment"].append(row)

    tb = pd.DataFrame({"dealer_id": te.dealer_id, "y": yte, "lr": scores(te, "logistic")[0], "xg": scores(te, "xgboost")[0],
                       "rule": baseline_scores("rule_seasonal_naive", te, prev)})
    fns = {"logistic_pr_auc": lambda d: average_precision_score(d.y, d.lr), "xgboost_pr_auc": lambda d: average_precision_score(d.y, d.xg),
           "rule_seasonal_naive_pr_auc": lambda d: average_precision_score(d.y, d.rule),
           "xgboost_minus_logistic_pr_auc": lambda d: average_precision_score(d.y, d.xg) - average_precision_score(d.y, d.lr),
           "logistic_minus_rule_pr_auc": lambda d: average_precision_score(d.y, d.lr) - average_precision_score(d.y, d.rule)}
    report["bootstrap"] = {k: ev.cluster_bootstrap(tb, f, n=bootstrap, seed=SEED) for k, f in fns.items()}
    return {"best": best, "chosen": chosen, "report": report, "frames": sp}


def _platt_prob(name: str, valid: pd.DataFrame, df: pd.DataFrame, prev: float) -> np.ndarray:
    s_va = baseline_scores(name, valid, prev)
    cal = ev.fit_platt(s_va, valid.label_miss_3m.astype(int).to_numpy())
    return cal(baseline_scores(name, df, prev))
