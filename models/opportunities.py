"""Customer and opportunity rankers: replacement (6m), parts (3m), PTx cross-sell (3m), CRM conversion (3m).

For each: a transparent rule baseline, logistic regression and XGBoost; the system is chosen on validation PR-AUC only
(the rule is kept if it wins); Platt calibration on validation; test scored once. Quarter-end origins. SYNTHETIC data.
"""
import time

import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from models import evaluation as ev
from pipelines.features import customer as C
from validation.leakage import assign_split

SEED = 42
NEGATIVE_SAMPLE = 0.05   # PTx only: share of negative TRAINING rows kept; validation, test and scoring use every row


def _label_parts(t, rows, a):
    pt = t["parts_transaction"]
    hit = pt.customer_id[(pt.transaction_date > a) & (pt.transaction_date <= a + pd.offsets.MonthEnd(3)) & (pt.net_usd > 0)]
    return rows.customer_id.isin(hit)


def _label_replace(t, rows, a):
    rs = t["retail_sale"]
    rs = rs[(rs.sale_date > a) & (rs.sale_date <= a + pd.offsets.MonthEnd(6))]
    rs = rs.merge(t["equipment_unit"][["unit_id", "product_id"]], on="unit_id").merge(t["product"][["product_id", "product_family"]], on="product_id")
    return pd.MultiIndex.from_frame(rows[["customer_id", "product_family"]]).isin(pd.MultiIndex.from_frame(rs[["customer_id", "product_family"]]))


def _label_ptx(t, rows, a):
    up = t["upgrade_purchase"]
    up = up[(up.purchase_date > a) & (up.purchase_date <= a + pd.offsets.MonthEnd(3))]
    return pd.MultiIndex.from_frame(rows[["unit_id", "upgrade_product_id"]]).isin(pd.MultiIndex.from_frame(up[["unit_id", "upgrade_product_id"]]))


def _label_won(t, rows, a):
    e = t["crm_stage_event"]
    won = e.opportunity_id[(e.stage == "won") & (e.event_date > a) & (e.event_date <= a + pd.offsets.MonthEnd(3))]
    return rows.opportunity_id.isin(won)


def _age_hours(d, ref):
    return d.oldest_age.rank(pct=True) + d.max_hours.fillna(0).rank(pct=True) + d.family_open_quotes


def _spend(d, ref):
    return d.parts_net_12m


def _popularity(d, ref):
    return d.upgrade_popularity * (1 + d.upgrades_bought)


def _stage_rate(d, ref):
    return d.stage.map(ref).fillna(0.0) - d.age_days * 1e-7   # ties within a stage: newest first


TASKS = {
    "replacement": {"rows": C.replacement_rows, "label": _label_replace, "horizon": 6, "k": 100, "baseline": _age_hours, "entity": "customer_id",
                    "numeric": C.CUSTOMER + ["family_units", "oldest_age", "newest_age", "max_hours", "family_open_quotes"],
                    "categorical": ["product_family", "crop_segment", "state"]},
    "aftermarket": {"rows": C.aftermarket_rows, "label": _label_parts, "horizon": 3, "k": 200, "baseline": _spend, "entity": "customer_id",
                    "numeric": C.CUSTOMER, "categorical": ["crop_segment", "state"]},
    "ptx": {"rows": C.ptx_rows, "label": _label_ptx, "horizon": 3, "k": 100, "baseline": _popularity, "entity": "unit_id",
            "numeric": C.CUSTOMER + ["age_years", "engine_hours", "upgrade_popularity"], "categorical": ["product_family", "upgrade_product_id", "crop_segment"]},
    "conversion": {"rows": C.conversion_rows, "label": _label_won, "horizon": 3, "k": 100, "baseline": _stage_rate, "entity": "opportunity_id",
                   "numeric": ["quoted_value_usd", "days_in_stage", "age_days", "days_to_close_estimate", "estimate_revisions", "opp_activity_90d",
                               "opp_demo", "has_financing_offer", "dealer_win_rate_12m"], "categorical": ["stage", "product_family"]},
}


def origins(data_end) -> list:
    end = pd.Timestamp(data_end)
    return [a for a in pd.date_range("2022-12-31", end, freq="QE")] + ([end] if end not in pd.date_range("2022-12-31", end, freq="QE") else [])


def panel(task: str, t: dict, data_end, keep_all: bool = False) -> pd.DataFrame:
    """Rows for every quarter-end origin with `split` and `y` (NaN when the outcome window is not complete)."""
    spec, out, rng = TASKS[task], [], np.random.default_rng(SEED)
    end = pd.Timestamp(data_end)
    for a in origins(data_end):
        rows = spec["rows"](t, a)
        split = assign_split(pd.Series([a]), spec["horizon"], data_end=data_end).iloc[0]
        complete = a + pd.offsets.MonthEnd(spec["horizon"]) <= end
        rows["y"] = np.asarray(spec["label"](t, rows, a), float) if complete else np.nan
        rows["split"] = split
        if task == "ptx" and not keep_all:
            if split == "train":
                rows = rows[(rows.y == 1) | (rng.random(len(rows)) < NEGATIVE_SAMPLE)]
            elif split not in ("validation", "test", "inference"):
                continue
        out.append(rows)
    return pd.concat(out, ignore_index=True)


def _design(spec, scale: bool):
    num = Pipeline([("impute", SimpleImputer(strategy="median", add_indicator=True, keep_empty_features=True))] + ([("scale", StandardScaler())] if scale else []))
    return ColumnTransformer([("num", num if scale else "passthrough", spec["numeric"]),
                              ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), spec["categorical"])])


def fit(task: str, p: pd.DataFrame) -> dict:
    spec = TASKS[task]
    sp = {s: p[(p.split == s) & p.y.notna()] for s in ("train", "validation", "test")}
    tr, va = sp["train"], sp["validation"]
    ref = tr.groupby("stage").y.mean() if task == "conversion" else None
    t0 = time.perf_counter()
    pre_l = _design(spec, True).fit(tr)
    lr = LogisticRegression(C=0.1, max_iter=300).fit(pre_l.transform(tr), tr.y)
    pre_x = _design(spec, False).fit(tr)
    bst = xgb.XGBClassifier(objective="binary:logistic", tree_method="hist", n_estimators=600, learning_rate=0.05, max_depth=4, min_child_weight=20,
                            subsample=0.8, eval_metric="logloss", early_stopping_rounds=30, random_state=SEED, n_jobs=4)
    bst.fit(pre_x.transform(tr), tr.y, eval_set=[(pre_x.transform(va), va.y)], verbose=False)
    systems = {"rule": lambda d: np.asarray(spec["baseline"](d, ref), float),
               "logistic": lambda d: lr.decision_function(pre_l.transform(d)),
               "xgboost": lambda d: bst.predict(pre_x.transform(d), output_margin=True)}
    val_ap = {n: float(average_precision_score(va.y, f(va))) for n, f in systems.items()}
    chosen = max(val_ap, key=val_ap.get)
    cal = ev.fit_platt(systems[chosen](va), va.y.astype(int).to_numpy())
    return {"task": task, "chosen": chosen, "score": systems[chosen], "systems": systems, "calibrate": cal, "validation_pr_auc": val_ap,
            "train_seconds": round(time.perf_counter() - t0, 2), "objects": {"logistic": (pre_l, lr), "xgboost": (pre_x, bst), "stage_rate": ref}}


def evaluate(task: str, fitted: dict, d: pd.DataFrame) -> dict:
    """Ranking quality on labelled rows: per-origin precision, lift and recall at K, plus PR-AUC and calibration."""
    k, y = TASKS[task]["k"], d.y.to_numpy()
    out = {"rows": int(len(d)), "positives": int(y.sum()), "prevalence": float(y.mean()), "origins": int(d.as_of.nunique()), "k": k, "systems": {}}
    for name, f in fitted["systems"].items():
        s = f(d)
        at = []
        for _, g in pd.DataFrame({"a": d.as_of.to_numpy(), "s": s, "y": y}).groupby("a"):
            top = g.sort_values("s", ascending=False, kind="stable").head(k)
            at.append((top.y.mean(), top.y.mean() / g.y.mean() if g.y.mean() else np.nan, top.y.sum() / g.y.sum() if g.y.sum() else np.nan))
        p, lift, rec = np.nanmean(np.array(at), axis=0)
        out["systems"][name] = {"pr_auc": float(average_precision_score(y, s)), "roc_auc": float(roc_auc_score(y, s)),
                                "precision_at_k": float(p), "lift_at_k": float(lift), "recall_at_k": float(rec)}
    prob = fitted["calibrate"](fitted["score"](d))
    out["brier"] = float(np.mean((prob - y) ** 2))
    out["mean_predicted"], out["observed"] = float(prob.mean()), float(y.mean())
    return out


def winback(t: dict, a) -> pd.DataFrame:
    """Rule (ML_METHODOLOGY 7): quiet >= 12 months and >= 1.5 x the customer's median gap. Nothing is fitted."""
    a = pd.Timestamp(a)
    parts = [t["retail_sale"][["customer_id", "sale_date", "retail_usd"]].rename(columns={"sale_date": "d", "retail_usd": "usd"}),
             t["service_record"][["customer_id", "service_date", "labor_usd"]].rename(columns={"service_date": "d", "labor_usd": "usd"}),
             t["parts_transaction"][["customer_id", "transaction_date", "net_usd"]].rename(columns={"transaction_date": "d", "net_usd": "usd"})]
    tx = pd.concat(parts)
    tx = tx[tx.d <= a]
    days = tx[["customer_id", "d"]].drop_duplicates().sort_values(["customer_id", "d"])
    gap = days.assign(g=days.groupby("customer_id").d.diff().dt.days).groupby("customer_id").g.median()
    last = days.groupby("customer_id").d.max()
    value = tx[tx.d > a - pd.DateOffset(months=36)].groupby("customer_id").usd.sum()
    r = pd.DataFrame({"months_inactive": (a - last).dt.days / 30.44, "inactivity_ratio": (a - last).dt.days / gap.where(gap > 0)})
    r = r[(r.months_inactive >= 12) & (r.inactivity_ratio >= 1.5)]
    r["value_36m_usd"] = value.reindex(r.index).fillna(0.0)
    r["score"] = np.minimum(r.inactivity_ratio, 4) * np.log1p(r.value_36m_usd)
    r = r.reset_index()
    r.insert(0, "as_of", a)
    return r.sort_values(["score", "customer_id"], ascending=[False, True]).reset_index(drop=True)


def evaluate_winback(t: dict, data_end, k: int = 100) -> dict:
    """Retrospective: did the flagged customers transact in the next 6 months, and do the top-k ranks return more?"""
    end, rows = pd.Timestamp(data_end), []
    tx = pd.concat([t["retail_sale"][["customer_id", "sale_date"]].rename(columns={"sale_date": "d"}),
                    t["service_record"][["customer_id", "service_date"]].rename(columns={"service_date": "d"}),
                    t["parts_transaction"][["customer_id", "transaction_date"]].rename(columns={"transaction_date": "d"})])
    for a in origins(data_end):
        if a + pd.offsets.MonthEnd(6) > end:
            continue
        r = winback(t, a)
        if r.empty:
            continue
        back = r.customer_id.isin(tx.customer_id[(tx.d > a) & (tx.d <= a + pd.offsets.MonthEnd(6))])
        rows.append({"as_of": str(a.date()), "eligible": int(len(r)), "returned_share": float(back.mean()), "returned_share_top_k": float(back.head(k).mean())})
    d = pd.DataFrame(rows)
    return {"k": k, "origins": len(d), "mean_eligible": float(d.eligible.mean()), "returned_share": float(d.returned_share.mean()),
            "returned_share_top_k": float(d.returned_share_top_k.mean())}
