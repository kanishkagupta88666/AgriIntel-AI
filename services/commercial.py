"""Forecasting, ranking, comparison and CRM services for MCP and the dashboard (SYNTHETIC data).

Same envelope as services.metrics / services.predictions. They read immutable model folders and one warehouse, both named by
`<root>/gold/active.json`; point `root` at the preview root to use unpublished candidate models.

Dealer ranking (owner decision 2026-12-16, rule `priority-2.0`): two views, one ordering score.
  highest financial risk  = services.predictions.rank_risks: provisional expected shortfall, whatever the queue status
  actionable priority     = rank_priorities here: queue status first, then the same score
The score is NOT multiplied by the miss probability, urgency or actionability. The money shown is projected shortfall.
Queue status: `actionable` when probability >= the model's validation threshold and score > 0; `manual_review` when the
probability is withheld as not applicable; `monitor` when the probability does not corroborate; `insufficient_evidence`
when there is no usable target or forecast.
Transparent review criteria, shown and never multiplied in:
  urgency       = mean of (a) first month's share of the window target x 1.5, capped at 1, and
                  (b) units whose floor plan expires within 60 days / units in stock x 3, capped at 1
  actionability (feasibility) = open pipeline value (due in the window at full weight, the rest at half) / shortfall, capped at 1
Nothing is acted on without a person's approval. `priority-1.0` (score x urgency x actionability weights) is kept only to
reproduce the documented experiment (`weighted=True`).
"""
import json
from datetime import date
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import xgboost as xgb

from contracts.models import Column, EvidenceRecord, Scope, ToolResult
from database import paths
from services.integrity import verify
from services.metrics import ModelUnavailable, ScopeError, _check_scope, _open, _result
from services.predictions import _models, _none, _read, applicability_warnings, applicable

PRIORITY_VERSION = "priority-2.0"


def priority_scores(d: pd.DataFrame, threshold: float) -> pd.DataFrame:
    """Pure rule over a frame with expected_shortfall_usd, projected_shortfall_usd, risk_probability, first_month_target_share,
    floorplan_60d, stock_units, pipe_due_value_usd, pipe_value_usd."""
    es = d.expected_shortfall_usd
    u_t = np.minimum(d.first_month_target_share.fillna(1 / 3) * 1.5, 1.0)
    u_f = np.minimum(d.floorplan_60d / d.stock_units.clip(lower=1) * 3, 1.0)
    urgency = (u_t + u_f) / 2
    gap = d.projected_shortfall_usd.where(d.projected_shortfall_usd > 0, es)
    reach = d.pipe_due_value_usd.fillna(0) + 0.5 * (d.pipe_value_usd - d.pipe_due_value_usd.fillna(0)).clip(lower=0)
    action = np.minimum(reach / gap.where(gap > 0), 1.0).fillna(0.0)
    status = np.where(es.isna(), "insufficient_evidence", np.where((d.risk_probability >= threshold) & (es > 0), "actionable",
                      np.where(es > 0, np.where(d.risk_probability.isna(), "manual_review", "monitor"), "no_exposure")))
    return pd.DataFrame({"urgency": urgency, "actionability": action, "priority_score": es * (0.5 + 0.5 * urgency) * (0.5 + 0.5 * action),
                         "gate_status": status}, index=d.index)


def _first_month_share(s, as_of) -> pd.Series:
    nxt = pd.Timestamp(as_of) + pd.offsets.MonthEnd(3)
    rows = s.con.execute("SELECT dealer_id, month, sum(target_retail_usd) t FROM sales_target WHERE month > ? AND month <= ? AND planned_on <= ? GROUP BY 1, 2",
                         [as_of, nxt.date(), as_of]).df()
    if rows.empty:
        return pd.Series(dtype=float)
    p = rows.pivot(index="dealer_id", columns="month", values="t").astype(float)
    return p.iloc[:, 0] / p.sum(axis=1)


def _reasons(r) -> str:
    out = [f"urgency {r.urgency:.2f}", f"open pipeline covers {r.actionability:.0%} of the gap"]
    return "; ".join(out + (["inputs unlike training data"] if {r.risk_status, r.revenue_status} - {"ok", "drift", "not_assessed"} else []))


def rank_priorities(scope: Scope, limit: int = 3, *, weighted: bool = False, root: Path | None = None) -> ToolResult:
    """Actionable-priority view: actionable dealers first, then manual review and monitor. The briefing is the default limit of 3."""
    if limit < 1:
        raise ValueError("limit must be at least 1")
    if scope.product_family or scope.hp_band:
        raise ScopeError("dealer risk is dealer-level: product_family and hp_band filters are not supported")
    a, rdir, rid, fid = _models(root)
    card = json.loads((rdir / "card.json").read_text())
    p = _read(str(rdir / "predictions.parquet"))
    d = applicable(p[pd.to_datetime(p.as_of).dt.date == scope.as_of_date], a, root)
    if d.empty:
        raise ScopeError(f"as_of_date {scope.as_of_date} is not a prediction origin")
    fv = _read(str(rdir / "feature_values.parquet"))[["prediction_id", "floorplan_60d", "stock_units", "pipe_due_value_usd", "pipe_value_usd"]]
    d = d.merge(fv, on="prediction_id")
    with _open(root) as s:
        _check_scope(s, scope)
        d["first_month_target_share"] = d.dealer_id.map(_first_month_share(s, scope.as_of_date))
        if scope.territory_id:
            d = d[d.territory_id == scope.territory_id]
        if scope.dealer_id:
            d = d[d.dealer_id == scope.dealer_id]
        d = d.join(priority_scores(d, card["threshold"]))
        order = d.gate_status.map({"actionable": 0, "manual_review": 1, "monitor": 1, "no_exposure": 2, "insufficient_evidence": 3})
        key = "priority_score" if weighted else "expected_shortfall_usd"
        d = d.assign(_o=order).sort_values(["_o", key, "dealer_id"], ascending=[True, False, True]).head(limit)
        d = d.assign(expected_shortfall_score=d.expected_shortfall_usd, review_reasons=[_reasons(r) for r in d.itertuples()])
        cols = [Column(name="rank", type="integer"), Column(name="dealer_id", type="string"), Column(name="gate_status", type="string"),
                Column(name="expected_shortfall_score", type="number", unit="provisional score"),
                Column(name="projected_shortfall_usd", type="number", unit="USD"), Column(name="risk_probability", type="number", unit="probability"),
                Column(name="urgency", type="number", unit="0-1"), Column(name="actionability", type="number", unit="0-1"),
                Column(name="review_reasons", type="string"), Column(name="prediction_id", type="string")]
        rows = []
        for i, r in enumerate(d.itertuples(index=False), 1):
            rows.append({"rank": i, **{c.name: _none(getattr(r, c.name)) for c in cols[1:]}})
        fallback = set(d.dealer_id[d.fallback])
        ev = [EvidenceRecord(evidence_class="synthetic_policy" if x["dealer_id"] in fallback else "prediction", metric="projected_shortfall_usd",
                             value=round(float(x["projected_shortfall_usd"]), 2), unit="USD",
                             scope=scope.model_copy(update={"dealer_id": x["dealer_id"], "territory_id": None}), source_kind="synthetic",
                             data_build_id=a["data_build_id"], model_id=None if x["dealer_id"] in fallback else fid)
              for x in rows if x["projected_shortfall_usd"] is not None]
        rule = "priority-1.0 (experiment reproduction)" if weighted else PRIORITY_VERSION
        warn = [f"ranking rule {rule}: queue status, then the provisional expected-shortfall score; urgency and actionability are review criteria, not multipliers",
                "the score is not validated money: read the gap from projected_shortfall_usd; pipeline value is gross potential",
                "a review queue only: any action needs a person's approval", *applicability_warnings(d)]
        return _result(s, root, cols, rows, ev, warn)


def _demand(root: Path | None):
    a = paths.read_active(root)
    verify(a, root)
    if not a or not a.get("demand_model_id"):
        raise ModelUnavailable("no demand model is published for this snapshot")
    d = (paths.data_root() if root is None else Path(root)) / "models" / a["demand_model_id"]
    card = json.loads((d / "card.json").read_text())
    if card["data_build_id"] != a["data_build_id"]:
        raise ModelUnavailable(f"{d.name} was trained on {card['data_build_id']}, not the active {a['data_build_id']}")
    return a, d, card


def _demand_applicability(d: pd.DataFrame, a: dict, root) -> tuple[pd.DataFrame, list[str], set]:
    """Seasonal-naive fallback for rows whose inputs the demand model should not be trusted on."""
    if not a.get("applicability_id"):
        return d, ["applicability of the inputs was not assessed for this model"], set()
    folder = (paths.data_root() if root is None else Path(root)) / "models" / a["applicability_id"]
    if json.loads((folder / "card.json").read_text())["models"]["demand_model_id"] != a["demand_model_id"]:
        raise ModelUnavailable(f"{folder.name} does not describe the active demand model")
    key = ["as_of", "territory_id", "product_family", "horizon"]
    d = d.merge(_read(str(folder / "demand.parquet")), on=key, how="left", validate="one_to_one")
    fb = d.action == "fallback"
    d.loc[fb, "forecast_units"] = d.loc[fb, "seasonal_naive_units"]
    d.loc[fb, ["low_80_units", "high_80_units"]] = np.nan
    odd = int((~d.applicability.isin(["ok", "drift"])).sum())
    w = [f"{odd} of {len(d)} rows have inputs unlike the training data"] if odd else []
    w += [f"{int(fb.sum())} rows are the seasonal-naive fallback, not the model"] if fb.any() else []
    return d, w, {(r.territory_id, r.product_family, int(r.horizon)) for r in d[fb].itertuples()}


def forecast_demand(scope: Scope, *, root: Path | None = None) -> ToolResult:
    """Unit demand by territory and product family for the 3 months after `as_of_date`, with 80% intervals."""
    if scope.dealer_id:
        raise ScopeError("no dealer-family forecast is supported (that model was rejected): request the dealer's territory and product family "
                         "for the supported aggregate forecast, and do not present it as a dealer forecast")
    if scope.hp_band:
        raise ScopeError("demand is forecast by territory and product family: hp_band is not supported")
    a, mdir, card = _demand(root)
    p = _read(str(mdir / "predictions.parquet"))
    with _open(root) as s:
        _check_scope(s, scope)
        d = p[pd.to_datetime(p.as_of).dt.date == scope.as_of_date]
        if d.empty:
            raise ScopeError(f"as_of_date {scope.as_of_date} is not a forecast origin")
        if scope.territory_id:
            d = d[d.territory_id == scope.territory_id]
        if scope.product_family:
            d = d[d.product_family == scope.product_family]
        d, app_warnings, fallback = _demand_applicability(d, a, root)
        cols = [Column(name="territory_id", type="string"), Column(name="product_family", type="string"), Column(name="month", type="date"),
                Column(name="horizon", type="integer"), Column(name="forecast_units", type="number", unit="units"),
                Column(name="low_80_units", type="number", unit="units"), Column(name="high_80_units", type="number", unit="units"),
                Column(name="seasonal_naive_units", type="number", unit="units"), Column(name="realized_units", type="number", unit="units")]
        rows, ev = [], []
        for r in d.sort_values(["territory_id", "product_family", "horizon"]).itertuples(index=False):
            row = {"territory_id": r.territory_id, "product_family": r.product_family, "month": pd.Timestamp(r.month).date(), "horizon": int(r.horizon),
                   "forecast_units": round(float(r.forecast_units), 2), "low_80_units": None if pd.isna(r.low_80_units) else round(float(r.low_80_units), 2),
                   "high_80_units": None if pd.isna(r.high_80_units) else round(float(r.high_80_units), 2),
                   "seasonal_naive_units": round(float(r.seasonal_naive_units), 2), "realized_units": _none(r.units)}
            rows.append(row)
            sc = scope.model_copy(update={"territory_id": r.territory_id, "product_family": r.product_family, "period_start": row["month"],
                                          "period_end": (pd.Timestamp(row["month"]) + pd.offsets.MonthEnd(0)).date()})
            fb = (r.territory_id, r.product_family, int(r.horizon)) in fallback
            ev.append(EvidenceRecord(evidence_class="synthetic_policy" if fb else "prediction", metric="forecast_units", value=row["forecast_units"], unit="units",
                                     scope=sc, source_kind="synthetic", data_build_id=a["data_build_id"], model_id=None if fb else card["model_id"]))
        return _result(s, root, cols, rows, ev, [f"Provisional system {card['system']}; intervals are empirical validation residuals",
                                                 "retail unit demand (not manufacturer wholesale); realized units appear only for complete months", *app_warnings])


def compare_dealers(scope: Scope, dealer_ids: list[str] | None = None, *, root: Path | None = None) -> ToolResult:
    """Dealers side by side over the 12 months to `as_of_date`: retail revenue, attainment, stock age and (if published) risk."""
    with _open(root) as s:
        _check_scope(s, scope)
        a = scope.as_of_date
        start = (pd.Timestamp(a) - pd.DateOffset(months=12) + pd.offsets.MonthEnd(0) + pd.Timedelta(days=1)).date()
        q = """WITH r AS (SELECT dealer_id, sum(retail_usd) rev, count(*) units FROM retail_sale WHERE sale_date BETWEEN ? AND ? GROUP BY 1),
          t AS (SELECT dealer_id, sum(target_retail_usd) tg FROM sales_target WHERE month BETWEEN ? AND ? AND planned_on <= ? GROUP BY 1),
          i AS (SELECT dealer_id, count(*) stock, count(*) FILTER (WHERE days_in_stock > 180) aged FROM inventory_snapshot
                WHERE snapshot_date = (SELECT max(snapshot_date) FROM inventory_snapshot WHERE snapshot_date <= ?) GROUP BY 1)
          SELECT d.dealer_id, d.territory_id, d.size_band, coalesce(r.rev, 0) retail_usd, coalesce(r.units, 0) retail_units, t.tg target_usd,
                 i.stock stock_units, i.aged aged_units FROM dealer d LEFT JOIN r USING (dealer_id) LEFT JOIN t USING (dealer_id) LEFT JOIN i USING (dealer_id)
          WHERE d.opened_on <= ?"""
        d = s.con.execute(q, [start, a, start, a, a, a, a]).df()
        if dealer_ids:
            unknown = set(dealer_ids) - set(d.dealer_id)
            if unknown:
                raise ScopeError(f"unknown dealer_id(s): {sorted(unknown)}")
            d = d[d.dealer_id.isin(dealer_ids)]
        if scope.territory_id:
            d = d[d.territory_id == scope.territory_id]
        d = d.assign(retail_usd=d.retail_usd.astype(float), target_usd=d.target_usd.astype(float))
        d["attainment"] = d.retail_usd / d.target_usd.where(d.target_usd > 0)
        d = d.sort_values(["attainment", "dealer_id"], na_position="last").reset_index(drop=True)
        cols = [Column(name="dealer_id", type="string"), Column(name="territory_id", type="string"), Column(name="size_band", type="string"),
                Column(name="retail_usd", type="number", unit="USD"), Column(name="retail_units", type="integer", unit="units"),
                Column(name="target_usd", type="number", unit="USD"), Column(name="attainment", type="number", unit="ratio"),
                Column(name="stock_units", type="number", unit="units"), Column(name="aged_units", type="number", unit="units")]
        rows = [{c.name: _none(getattr(r, c.name)) for c in cols} for r in d.itertuples(index=False)]
        ev = [EvidenceRecord(evidence_class="observation", metric="attainment", value=None if r["attainment"] is None else round(float(r["attainment"]), 4), unit="ratio",
                             availability="available" if r["attainment"] is not None else "missing",
                             scope=scope.model_copy(update={"dealer_id": r["dealer_id"], "territory_id": None, "period_start": start, "period_end": a}),
                             source_kind="synthetic", data_build_id=s.build_id) for r in rows]
        return _result(s, root, cols, rows, ev, [f"trailing 12 months {start} to {a}; ordered by attainment, lowest first; null target gives null attainment"])


def get_crm_stage_metrics(scope: Scope, *, root: Path | None = None) -> ToolResult:
    """CRM funnel as of `as_of_date`: open opportunities by stage and value, and 12-month win rate and cycle length of closed ones."""
    if scope.hp_band:
        raise ScopeError("hp_band is not supported for CRM metrics")
    with _open(root) as s:
        _check_scope(s, scope)
        a = scope.as_of_date
        fam = "AND p.product_family = $fam" if scope.product_family else ""
        dl = ("AND o.dealer_id = $dealer" if scope.dealer_id else "") + (" AND d.territory_id = $terr" if scope.territory_id else "")
        params = {"a": a, "y": (pd.Timestamp(a) - pd.DateOffset(months=12)).date()}
        for k, v in (("fam", scope.product_family), ("dealer", scope.dealer_id), ("terr", scope.territory_id)):
            if v:
                params[k] = v
        base = f"""WITH last AS (SELECT opportunity_id, arg_max(stage, sequence) stage, max(event_date) d FROM crm_stage_event WHERE event_date <= $a GROUP BY 1),
          o2 AS (SELECT o.*, l.stage, l.d FROM crm_opportunity o JOIN last l USING (opportunity_id) JOIN dealer d ON d.dealer_id = o.dealer_id
                 JOIN product p ON p.product_id = o.quoted_product_id WHERE o.created_on <= $a {dl} {fam})"""
        openq = s.con.execute(base + " SELECT stage, count(*) n, sum(quoted_value_usd) v FROM o2 WHERE stage NOT IN ('won','lost') GROUP BY 1", {k: v for k, v in params.items() if k != "y"}).fetchall()
        closed = s.con.execute(base + """ SELECT count(*) FILTER (WHERE stage = 'won'), count(*), median(d - created_on) FILTER (WHERE stage = 'won')
                                         FROM o2 WHERE stage IN ('won','lost') AND d > $y""", params).fetchone()
        cols = [Column(name="metric", type="string"), Column(name="stage", type="string"), Column(name="value", type="number")]
        rows = []
        for stage, n, v in sorted(openq):
            rows += [{"metric": "open_opportunities", "stage": stage, "value": int(n)}, {"metric": "open_quoted_value_usd", "stage": stage, "value": round(float(v), 2)}]
        rows += [{"metric": "win_rate_closed_12m", "stage": None, "value": round(closed[0] / closed[1], 4) if closed[1] else None},
                 {"metric": "closed_12m", "stage": None, "value": int(closed[1])},
                 {"metric": "median_days_to_win_12m", "stage": None, "value": None if closed[2] is None else float(closed[2].days if hasattr(closed[2], "days") else closed[2])}]
        ev = [EvidenceRecord(evidence_class="observation", metric=r["metric"] + (f":{r['stage']}" if r["stage"] else ""), value=r["value"],
                             availability="available" if r["value"] is not None else "undefined", unit=None, scope=scope, source_kind="synthetic", data_build_id=s.build_id) for r in rows]
        return _result(s, root, cols, rows, ev, ["product family is the QUOTED product; quoted value is gross potential, not expected revenue"])


def explain_forecast(kind: str, key: str, top: int = 5, *, root: Path | None = None) -> ToolResult:
    """Contributions behind one revenue forecast (`key` = prediction_id) or demand forecast
    (`key` = as_of|territory_id|product_family|horizon), computed on request from the published model and its saved inputs.
    Returns `error` = explanation_unavailable: ... when there is nothing faithful to show."""
    if kind not in ("revenue", "demand"):
        raise ScopeError("kind must be revenue or demand")
    a = paths.read_active(root)
    verify(a, root)
    model_key = {"revenue": "forecast_model_id", "demand": "demand_model_id"}[kind]
    if not a or not a.get(model_key):
        raise ModelUnavailable(f"no {kind} model is published for this snapshot")

    def unavailable(reason: str) -> ToolResult:
        return ToolResult(data_build_id=a["data_build_id"], error=f"explanation_unavailable: {reason}", warnings=["no contributions are shown for this record"])

    if not a.get("applicability_id"):
        return unavailable("the model inputs were not saved for these models")
    base_dir = (paths.data_root() if root is None else Path(root)) / "models"
    folder = base_dir / a["applicability_id"]
    if json.loads((folder / "card.json").read_text())["models"][model_key] != a[model_key]:
        raise ModelUnavailable(f"{folder.name} does not describe the active {kind} model")
    inputs, status = _read(str(folder / f"{kind}_inputs.parquet")), _read(str(folder / f"{kind}.parquet"))
    if kind == "revenue":
        keys = inputs.prediction_id
    else:
        keys = pd.to_datetime(inputs.as_of).dt.strftime("%Y-%m-%d") + "|" + inputs.territory_id + "|" + inputs.product_family + "|" + inputs.horizon.astype(str)
    hit = np.flatnonzero(keys.to_numpy() == key)
    if not len(hit):
        return unavailable(f"{key!r} was not forecast")
    if status.action.iloc[hit[0]] == "fallback":
        return unavailable("this forecast is a fallback baseline, not the model")
    saved = joblib.load(base_dir / a[model_key] / "model.joblib")
    if saved.get("model") is None or not hasattr(saved["model"], "get_booster"):
        return unavailable(f"the served {kind} system is a baseline with no model contributions")
    model, row = saved["model"], inputs.iloc[hit[:1]]
    X = xgb.DMatrix(saved["pre"].transform(row))
    best = getattr(model, "best_iteration", None)
    c = model.get_booster().predict(X, pred_contribs=True, iteration_range=(0, best + 1) if best is not None else (0, 0))[0]
    names = [n.split("__", 1)[1] for n in saved["pre"].get_feature_names_out()]
    s = pd.Series(c[:-1], index=names)
    cats = ["territory_id", "size_band", "product_family"]
    s = s.groupby([next((k for k in cats if n.startswith(k + "_")), n) for n in names]).sum()
    lead = s.abs().sort_values(ascending=False).index[:top]
    scale = "ratio to trailing-quarter revenue" if kind == "revenue" else "log units" if "poisson" in str(model.objective) or "tweedie" in str(model.objective) else "units"
    rows = [{"rank": i, "feature": f, "value": str(row[f].iloc[0]), "contribution": float(s[f]), "scale": scale} for i, f in enumerate(lead, 1)]
    rows += [{"rank": None, "feature": "(all other features)", "value": None, "contribution": float(s.drop(lead).sum()), "scale": scale},
             {"rank": None, "feature": "(base value)", "value": None, "contribution": float(c[-1]), "scale": scale}]
    cols = [Column(name="rank", type="integer"), Column(name="feature", type="string"), Column(name="value", type="string"),
            Column(name="contribution", type="number"), Column(name="scale", type="string")]
    sc = Scope(as_of_date=date.fromisoformat(a["as_of_date"]))
    ev = [EvidenceRecord(evidence_class="attribution", metric=f"contribution:{r['feature']}", value=r["contribution"], unit=None, scope=sc,
                         source_kind="synthetic", data_build_id=a["data_build_id"], model_id=a[model_key]) for r in rows[:top]]
    return ToolResult(data_build_id=a["data_build_id"], columns=cols, rows=rows, evidence=ev,
                      warnings=["contributions describe the model on synthetic data; they are not causes",
                                "base plus contributions equals the model's raw output on the stated scale"])
