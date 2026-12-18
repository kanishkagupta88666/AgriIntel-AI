"""Applicability of the dealer risk, revenue and demand models, and the coverage-against-performance evidence for all models.

    python -m models.applicability_build

Writes an immutable `applicability-<build>-<hash>` folder beside the served models (statuses, references, model inputs for
on-demand explanations) and `artifacts/evaluation/ml/v2/applicability.json`. Nothing is retrained. SYNTHETIC data.
"""
import hashlib
import json

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, brier_score_loss

from models import applicability as A, candidate_run, data, demand, features as FE, opportunity_run as R, revenue, train
from models.candidates import CONFIG

DEMAND_KEY = ["as_of", "territory_id", "product_family", "horizon"]


def dealer_frames(models, active) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(raw dealer features with predictions, forecast design matrix), one row per prediction."""
    rdir = models / active["risk_model_id"]
    p = pd.read_parquet(rdir / "predictions.parquet").drop(columns=["territory_id", "size_band"])
    d = p.merge(pd.read_parquet(rdir / "feature_values.parquet"), on="prediction_id")
    d["split"] = d.evaluation_role.str.split().str[0]
    return d, pd.concat([revenue.design(d), d[FE.CATEGORICAL]], axis=1)


def _part(y, pred, mask, kind) -> dict:
    y, pred = y[mask], pred[mask]
    if not len(y):
        return {"n": 0}
    if kind == "forecast":
        return {"n": int(len(y)), "wape": float(np.abs(pred - y).sum() / y.sum())}
    out = {"n": int(len(y)), "observed": float(y.mean()), "mean_predicted": float(pred.mean()), "brier": float(brier_score_loss(y, pred))}
    if 0 < y.sum() < len(y):
        out["pr_auc"] = float(average_precision_score(y, pred))
    return out


def coverage(task, frame, split, status, y=None, pred=None, fallback=None, kind="classification") -> dict:
    out = {}
    for s in ("validation", "test", "inference"):
        m = (split == s).to_numpy()
        st = status[m]
        flagged = (~st.applicability.isin(["ok", "drift"])).to_numpy()
        row = {"rows": int(m.sum()), "status": {k: int(v) for k, v in st.applicability.value_counts().items()},
               "action": {k: int(v) for k, v in st.action.value_counts().items()},
               "covered_share": float(1 - st.action.isin(["withhold", "fallback"]).mean()),
               "top_reasons_of_flagged": {k: int(v) for k, v in st.applicability_reason[flagged].value_counts().head(4).items()}}
        if y is not None and s != "inference":
            yy, pp = y[m], pred[m]
            row |= {"all": _part(yy, pp, np.ones(len(yy), bool), kind), "ok_or_drift": _part(yy, pp, ~flagged, kind), "flagged": _part(yy, pp, flagged, kind)}
            if fallback is not None:
                row["flagged_fallback"] = _part(yy, fallback[m], flagged, kind)
        out[s] = row
    return out


def main():
    root = candidate_run.preview_root()
    active = json.loads((root / "gold" / "active.json").read_text())
    models, refs, frames, report = root / "models", {}, {}, {}
    t, info = data.load_tables(root)
    d, design = dealer_frames(models, active)
    num = {"risk": (d, FE.NUMERIC, FE.CATEGORICAL), "revenue": (design, revenue.FEATURES, FE.CATEGORICAL)}
    for task, (x, numeric, categorical) in num.items():
        refs[task] = A.fit_reference(x[d.split == "train"], x[d.split == "validation"], list(numeric), list(categorical))
    status = {task: A.apply(task, num[task][0], refs[task]) for task in num}
    raw = A.apply("revenue", d, A.fit_reference(d[d.split == "train"], d[d.split == "validation"], list(FE.NUMERIC), list(FE.CATEGORICAL)))
    hard = raw.applicability.isin(A.HARD)      # impossible raw inputs cannot hide inside the forecast's ratios
    status["revenue"].loc[hard, ["applicability", "applicability_reason", "action"]] = raw.loc[hard, ["applicability", "applicability_reason", "action"]]
    fallback = (d.rev_12m / 4).to_numpy(float)
    labelled = d.realized_revenue_usd.notna()
    split = d.split.where(labelled | (d.split == "inference"), "unlabelled")
    report["risk"] = coverage("risk", d, split, status["risk"], d.realized_miss.astype(float).to_numpy(), d.risk_probability.to_numpy())
    report["revenue"] = coverage("revenue", d, split, status["revenue"], d.realized_revenue_usd.to_numpy(float), d.forecast_revenue_usd.to_numpy(float),
                                 fallback, "forecast")
    ids = d[["prediction_id"]]
    frames["risk"] = pd.concat([ids, status["risk"]], axis=1)
    frames["revenue"] = pd.concat([ids, status["revenue"].assign(fallback_usd=fallback)], axis=1)
    frames["revenue_inputs"] = pd.concat([ids, design], axis=1)

    panel = demand.panel(t, info["as_of_date"])
    preds = pd.read_parquet(models / active["demand_model_id"] / "predictions.parquet")
    q = panel.merge(preds[DEMAND_KEY + ["forecast_units", "seasonal_naive_units"]], on=DEMAND_KEY)
    refs["demand"] = A.fit_reference(q[q.split == "train"], q[q.split == "validation"], list(demand.F.NUMERIC), list(demand.F.CATEGORICAL))
    st = A.apply("demand", q, refs["demand"])
    report["demand"] = coverage("demand", q, q.split, st, q.units.to_numpy(float), q.forecast_units.to_numpy(float),
                                q.seasonal_naive_units.to_numpy(float), "forecast")
    frames["demand"] = pd.concat([q[DEMAND_KEY], st], axis=1)
    frames["demand_inputs"] = q[DEMAND_KEY + [c for c in demand.F.NUMERIC + demand.F.CATEGORICAL if c not in DEMAND_KEY]]

    for task in [*R.O.TASKS, "winback"]:
        champ = R.champion(task, t, info["as_of_date"])
        p = champ["panel"]
        numeric, categorical = R.input_columns(champ)
        refs[task] = A.fit_reference(p[p.split == "train"], p[p.split == "validation"], numeric, categorical)
        st = A.apply(task, p, refs[task])
        known = p.y.notna() & p.split.isin(["validation", "test"])
        pred = np.full(len(p), np.nan)
        if not champ["eligibility_only"]:
            pred[known] = champ["calibrate"](champ["score"](p[known]))
        report[task] = coverage(task, p, p.split.where(known | (p.split == "inference"), "unlabelled"), st,
                                None if champ["eligibility_only"] else p.y.astype(float).to_numpy(), pred)
        if task == "winback":
            now = p.split == "inference"
            held = now & (st.action == "withhold")
            report[task]["inference"]["value_36m_usd_share_withheld"] = float(p.value_36m_usd[held].sum() / p.value_36m_usd[now].sum())
            report[task]["shift_months_inactive_max"] = {s: float(g.months_inactive.max()) for s, g in p.groupby("split") if s != "purged"}

    mid = train.model_id("applicability", "envelope", info["data_build_id"],
                         {"references": hashlib.sha256(json.dumps(refs, sort_keys=True).encode()).hexdigest(), "models": {k: active[k] for k in
                          ("risk_model_id", "forecast_model_id", "demand_model_id")}, "actions": CONFIG["applicability"]["actions"]})

    def write(out):
        for name, frame in frames.items():
            frame.to_parquet(out / f"{name}.parquet", index=False)
        (out / "references.json").write_text(json.dumps(refs, indent=2))
        (out / "card.json").write_text(json.dumps({"model_id": mid, "data_build_id": info["data_build_id"], "policy": CONFIG["applicability"],
                                                   "models": {k: active[k] for k in ("risk_model_id", "forecast_model_id", "demand_model_id")}}, indent=2))
    if not (models / mid).exists():
        train._publish_dir(root, mid, write)
    active["applicability_id"] = mid
    (root / "gold" / "active.json").write_text(json.dumps(active, indent=2))
    (candidate_run.REPORTS / "applicability.json").write_text(json.dumps(report, indent=2))
    for task, r in report.items():
        print(task, {s: (r[s]["rows"], r[s]["action"]) for s in ("validation", "inference")})
    print(mid)


if __name__ == "__main__":
    main()
