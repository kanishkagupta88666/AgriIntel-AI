"""C4 prediction functions: predict_dealer_risk, rank_risks, explain_prediction (SYNTHETIC data).

They read the immutable model folders named by `gold/active.json`; nothing is computed on request, so a result is exactly
what `python -m models.train` published and tested. Four different quantities are never mixed:
- risk probability: calibrated chance that the dealer misses its target over the next 3 complete months;
- projected shortfall = max(target - point forecast, 0), USD, the only monetary estimate of the gap;
- expected shortfall = E[max(target - revenue, 0)] over validation residuals: a PROVISIONAL ordering score, not validated money
  (not multiplied by the probability);
- realized shortfall: what actually happened, only once the 3 months are over (a backtest, never a prediction).
"""
import json
from datetime import date
from functools import lru_cache
from pathlib import Path

import pandas as pd

from contracts.models import Column, EvidenceRecord, Scope, ToolResult
from database import paths
from services.integrity import verify
from services.metrics import ModelUnavailable, ScopeError, _check_scope, _open

NOT_CAUSAL = "attributions describe the model on synthetic data and are not causal explanations"


@lru_cache(maxsize=8)
def _read(path: str) -> pd.DataFrame:
    return pd.read_parquet(path)  # model folders are immutable, so caching by path is safe


def _models(root: Path | None):
    a = paths.read_active(root)
    verify(a, root)
    if not a or not a.get("risk_model_id") or not a.get("forecast_model_id"):
        raise ModelUnavailable("no risk and forecast model published for the active snapshot")
    rd = paths.data_root() if root is None else Path(root)
    rdir, fdir = rd / "models" / a["risk_model_id"], rd / "models" / a["forecast_model_id"]
    for d in (rdir, fdir):
        card = json.loads((d / "card.json").read_text())
        if card["data_build_id"] != a["data_build_id"]:
            raise ModelUnavailable(f"{d.name} was trained on {card['data_build_id']}, not the active {a['data_build_id']}")
    return a, rdir, a["risk_model_id"], a["forecast_model_id"]


def applicable(p: pd.DataFrame, a: dict, root: Path | None) -> pd.DataFrame:
    """Apply the published applicability statuses: withhold the risk probability, or replace the revenue forecast by the
    trailing-quarter fallback, where the policy says so. Adds assessment columns; the model folders stay untouched."""
    verify(a, root)
    p = p.assign(risk_status="not_assessed", revenue_status="not_assessed", risk_reason="", revenue_reason="", fallback=False)
    if not a.get("applicability_id"):
        return p
    d = (paths.data_root() if root is None else Path(root)) / "models" / a["applicability_id"]
    card = json.loads((d / "card.json").read_text())
    if card["data_build_id"] != a["data_build_id"] or any(card["models"][k] != a[k] for k in ("risk_model_id", "forecast_model_id")):
        raise ModelUnavailable(f"{d.name} does not describe the active models")
    risk = _read(str(d / "risk.parquet")).set_index("prediction_id").loc[p.prediction_id]
    rev = _read(str(d / "revenue.parquet")).set_index("prediction_id").loc[p.prediction_id]
    p["risk_status"], p["risk_reason"] = risk.applicability.to_numpy(), risk.applicability_reason.to_numpy()
    p["revenue_status"], p["revenue_reason"] = rev.applicability.to_numpy(), rev.applicability_reason.to_numpy()
    p.loc[risk.action.to_numpy() == "withhold", "risk_probability"] = float("nan")
    fb = rev.action.to_numpy() == "fallback"
    value = rev.fallback_usd.to_numpy()[fb]
    p["fallback"] = fb
    p.loc[fb, "forecast_revenue_usd"] = value
    p.loc[fb, ["forecast_low_80_usd", "forecast_high_80_usd", "expected_shortfall_usd"]] = float("nan")
    p.loc[fb, "projected_shortfall_usd"] = (p.loc[fb, "target_usd"] - value).clip(lower=0)
    return p


def applicability_warnings(d: pd.DataFrame) -> list[str]:
    if not len(d):
        return []
    if (d.risk_status == "not_assessed").all():
        return ["applicability of the inputs was not assessed for these models"]
    out = []
    for label, col, why in (("risk probability", "risk_status", "risk_reason"), ("revenue forecast", "revenue_status", "revenue_reason")):
        hit = d[~d[col].isin(["ok", "drift"])]
        if len(hit):
            some = "; ".join(f"{r.dealer_id} {getattr(r, col)} ({getattr(r, why)})" for r in hit.head(5).itertuples())
            out.append(f"{label}: {len(hit)} of {len(d)} rows have inputs unlike the training data, review before use: {some}")
    n = int(d.risk_probability.isna().sum())
    if n:
        out.append(f"{n} risk probabilities are withheld as not applicable")
    if d.fallback.any():
        out.append(f"{int(d.fallback.sum())} forecasts are the trailing-quarter fallback, not the model: no interval or expected shortfall")
    return out


def _none(x):
    return None if pd.isna(x) else x


PRED_COLUMNS = [
    Column(name="dealer_id", type="string"), Column(name="territory_id", type="string"), Column(name="as_of", type="date"),
    Column(name="window_start", type="date"), Column(name="window_end", type="date"),
    Column(name="risk_probability", type="number", unit="probability"), Column(name="forecast_revenue_usd", type="number", unit="USD"),
    Column(name="forecast_low_80_usd", type="number", unit="USD"), Column(name="forecast_high_80_usd", type="number", unit="USD"),
    Column(name="target_usd", type="number", unit="USD"), Column(name="projected_shortfall_usd", type="number", unit="USD"),
    Column(name="expected_shortfall_usd", type="number", unit="provisional score"), Column(name="realized_revenue_usd", type="number", unit="USD"),
    Column(name="realized_shortfall_usd", type="number", unit="USD"), Column(name="evaluation_role", type="string"),
    Column(name="prediction_id", type="string")]


def _select(scope: Scope, root) -> tuple[pd.DataFrame, str, str, str, str]:
    if scope.product_family is not None or scope.hp_band is not None:
        raise ScopeError("risk and revenue forecasts are dealer-level: product_family and hp_band filters are not supported")
    with _open(root) as s:
        _check_scope(s, scope)
        build_id = s.build_id
    a, rdir, rid, fid = _models(root)
    if a["data_build_id"] != build_id:
        raise ModelUnavailable("active.json changed while the request ran")
    p = _read(str(rdir / "predictions.parquet"))
    origins = set(pd.to_datetime(p.as_of).dt.date)
    if scope.as_of_date not in origins:
        raise ScopeError(f"as_of_date {scope.as_of_date} is not a prediction origin: use a month end from "
                         f"{min(origins)} to {max(origins)}")
    d = applicable(p[pd.to_datetime(p.as_of).dt.date == scope.as_of_date], a, root)
    if scope.territory_id:
        d = d[d.territory_id == scope.territory_id]
    if scope.dealer_id:
        d = d[d.dealer_id == scope.dealer_id]
    return d.reset_index(drop=True), build_id, rid, fid, str(rdir)


def _rows(d: pd.DataFrame) -> list[dict]:
    out = []
    for r in d.itertuples(index=False):
        row = {c.name: _none(getattr(r, c.name)) for c in PRED_COLUMNS}
        for k in ("as_of", "window_start", "window_end"):
            row[k] = pd.Timestamp(row[k]).date()
        for k in ("risk_probability", "forecast_revenue_usd", "forecast_low_80_usd", "forecast_high_80_usd", "target_usd",
                  "projected_shortfall_usd", "expected_shortfall_usd", "realized_revenue_usd", "realized_shortfall_usd"):
            row[k] = None if row[k] is None else round(float(row[k]), 4 if k == "risk_probability" else 2)
        out.append(row)
    return out


def _evidence(rows, scope: Scope, build_id, rid, fid, fallback: frozenset = frozenset()) -> list[EvidenceRecord]:
    ev = []
    for r in rows:
        one = scope.model_copy(update={"as_of_date": r["as_of"], "dealer_id": r["dealer_id"], "period_start": r["window_start"],
                                       "period_end": r["window_end"], "territory_id": None})
        for metric, unit, cls, mid in (("risk_probability", "probability", "prediction", rid), ("forecast_revenue_usd", "USD", "prediction", fid),
                                       ("projected_shortfall_usd", "USD", "prediction", fid),
                                       ("realized_revenue_usd", "USD", "observation", None), ("realized_shortfall_usd", "USD", "observation", None)):
            if r["dealer_id"] in fallback and mid == fid:
                cls, mid = "synthetic_policy", None
            if r[metric] is not None:
                ev.append(EvidenceRecord(evidence_class=cls, metric=metric, value=r[metric], unit=unit, scope=one,
                                         source_kind="synthetic", data_build_id=build_id, model_id=mid))
    return ev


def _warnings(d: pd.DataFrame) -> list[str]:
    w = ["projected_shortfall_usd = max(target - point forecast, 0) is the monetary estimate; expected_shortfall_usd is a provisional "
         "ordering score over validation residuals, not validated money, and is not multiplied by risk_probability; realized values "
         "appear only after the 3 months are observed"] + applicability_warnings(d)
    roles = set(d.evaluation_role)
    if any(r.startswith("train") for r in roles):
        w.append("some rows are in-sample: the models were fitted on these windows, so their accuracy must not be quoted")
    if any(r.startswith("validation") for r in roles):
        w.append("some rows are validation windows, used to choose and calibrate the models")
    n = int(d.target_usd.isna().sum())
    if n:
        w.append(f"{n} dealers have no usable target for the window (missing or zero): shortfall is null for them")
    return w


def predict_dealer_risk(scope: Scope, *, root: Path | None = None) -> ToolResult:
    """Per dealer: risk probability, forecast revenue, target, projected and expected shortfall, and realized values if known."""
    d, build_id, rid, fid, _ = _select(scope, root)
    rows = _rows(d)
    return ToolResult(data_build_id=build_id, columns=PRED_COLUMNS, rows=rows,
                      evidence=_evidence(rows, scope, build_id, rid, fid, frozenset(d.dealer_id[d.fallback])), warnings=_warnings(d))


def rank_risks(scope: Scope, limit: int = 10, *, root: Path | None = None) -> ToolResult:
    """Highest-financial-risk view: dealers ordered by the provisional expected-shortfall score, largest first. The money shown
    is projected shortfall; the risk probability sits beside it. The actionable queue is commercial.rank_priorities."""
    if limit < 1:
        raise ValueError("limit must be at least 1")
    d, build_id, rid, fid, _ = _select(scope, root)
    ok = d[d.projected_shortfall_usd.notna()].sort_values(["expected_shortfall_usd", "projected_shortfall_usd", "dealer_id"],
                                                          ascending=[False, False, True]).head(limit)
    rows = [{"rank": i + 1, **r} for i, r in enumerate(_rows(ok))]
    cols = [Column(name="rank", type="integer"), *PRED_COLUMNS]
    w = _warnings(d) + ["ranked by the provisional expected-shortfall score; read the money from projected_shortfall_usd; risk_probability "
                        "is shown beside it and is not multiplied into the ranking"]
    skipped = len(d) - int(d.projected_shortfall_usd.notna().sum())
    if skipped:
        w.append(f"{skipped} dealers without a usable target are not ranked")
    return ToolResult(data_build_id=build_id, columns=cols, rows=rows,
                      evidence=_evidence(rows, scope, build_id, rid, fid, frozenset(d.dealer_id[d.fallback])), warnings=w)


def explain_prediction(prediction_id: str, top: int = 5, *, root: Path | None = None) -> ToolResult:
    """Top signed contributions to the risk model's log-odds margin for one prediction."""
    a, rdir, rid, _ = _models(root)
    p = _read(str(rdir / "predictions.parquet"))
    hit = p[p.prediction_id == prediction_id]
    if hit.empty:
        raise ScopeError(f"unknown prediction_id {prediction_id!r}")
    if applicable(hit, a, root).risk_probability.isna().any():
        raise ModelUnavailable("withheld risk cannot be explained")
    c = _read(str(rdir / "contributions.parquet")).set_index("prediction_id").loc[prediction_id]
    fv = _read(str(rdir / "feature_values.parquet")).set_index("prediction_id").loc[prediction_id]
    r = hit.iloc[0]
    contrib = c[[k for k in c.index if k.startswith("c__")]].astype(float)
    contrib.index = [k[3:] for k in contrib.index]
    order = contrib.abs().sort_values(ascending=False).index
    rows = []
    for i, f in enumerate(order[:top], 1):
        v = fv[f]
        rows.append({"rank": i, "feature": f, "feature_value": None if pd.isna(v) else str(v if isinstance(v, str) else round(float(v), 4)),
                     "contribution_logodds": round(float(contrib[f]), 6),
                     "direction": "raises miss risk" if contrib[f] > 0 else "lowers miss risk"})
    rest = float(contrib[order[top:]].sum())
    rows.append({"rank": None, "feature": "(all other features)", "feature_value": None, "contribution_logodds": round(rest, 6), "direction": None})
    rows.append({"rank": None, "feature": "(base value)", "feature_value": None, "contribution_logodds": round(float(c["base_value"]), 6), "direction": None})
    rows.append({"rank": None, "feature": "(margin)", "feature_value": None, "contribution_logodds": round(float(c["margin"]), 6), "direction": None})
    cols = [Column(name="rank", type="integer"), Column(name="feature", type="string"), Column(name="feature_value", type="string"),
            Column(name="contribution_logodds", type="number", unit="log-odds"), Column(name="direction", type="string")]
    when = pd.Timestamp(r.as_of).date()
    scope = Scope(as_of_date=when, dealer_id=r.dealer_id, period_start=pd.Timestamp(r.window_start).date(), period_end=pd.Timestamp(r.window_end).date())
    ev = [EvidenceRecord(evidence_class="attribution", metric=f"logodds_contribution:{x['feature']}", value=x["contribution_logodds"],
                         unit="log-odds", scope=scope, source_kind="synthetic", data_build_id=a["data_build_id"], model_id=rid)
          for x in rows[:top]]
    w = [f"{NOT_CAUSAL}",
         "contributions explain the model's ranking margin (log-odds); the probability is a monotone calibration of that margin",
         "base + sum of contributions = margin (additivity checked to 1e-4 when the model was published)"]
    return ToolResult(data_build_id=a["data_build_id"], columns=cols, rows=rows, evidence=ev, warnings=w)
