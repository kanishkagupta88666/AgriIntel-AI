"""Forecasting, ranking, comparison and CRM services for MCP and the dashboard (SYNTHETIC data).

Same envelope as services.metrics / services.predictions. They read immutable model folders and one warehouse, both named by
`<root>/gold/active.json`; point `root` at the preview root to use unpublished candidate models.

Priority rule `priority-1.0` (documented, not learned):
  exposure      = expected_shortfall_usd (already unconditional: NOT multiplied by the miss probability)
  urgency       = mean of (a) first month's share of the window target x 1.5, capped at 1, and
                  (b) units whose floor plan expires within 60 days / units in stock x 3, capped at 1
  actionability = open pipeline value (due in the window at full weight, the rest at half) / shortfall, capped at 1
  priority      = exposure x (0.5 + 0.5 urgency) x (0.5 + 0.5 actionability)
Gate: `actionable` when probability >= the model's validation threshold and exposure > 0; `monitor` when exposure > 0 but the
probability does not corroborate it; `insufficient_evidence` when there is no usable target.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

from contracts.models import Column, EvidenceRecord, Scope, ToolResult
from database import paths
from models.candidates import CandidateError, verify_model_folder
from services.metrics import ModelUnavailable, ScopeError, _check_scope, _open, _result
from services.predictions import _models, _none, _read

PRIORITY_VERSION = "priority-1.0"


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
                      np.where(es > 0, "monitor", "no_exposure")))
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


def rank_priorities(scope: Scope, limit: int = 3, *, root: Path | None = None) -> ToolResult:
    """Dealers ranked by priority-1.0: actionable first, then monitor. The morning briefing is the default limit of 3."""
    if limit < 1:
        raise ValueError("limit must be at least 1")
    if scope.product_family or scope.hp_band:
        raise ScopeError("dealer risk is dealer-level: product_family and hp_band filters are not supported")
    a, rdir, rid, fid = _models(root)
    card = json.loads((rdir / "card.json").read_text())
    p = _read(str(rdir / "predictions.parquet"))
    d = p[pd.to_datetime(p.as_of).dt.date == scope.as_of_date]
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
        order = d.gate_status.map({"actionable": 0, "monitor": 1, "no_exposure": 2, "insufficient_evidence": 3})
        d = d.assign(_o=order).sort_values(["_o", "priority_score", "dealer_id"], ascending=[True, False, True]).head(limit)
        cols = [Column(name="rank", type="integer"), Column(name="dealer_id", type="string"), Column(name="gate_status", type="string"),
                Column(name="priority_score", type="number", unit="USD-weighted"), Column(name="expected_shortfall_usd", type="number", unit="USD"),
                Column(name="projected_shortfall_usd", type="number", unit="USD"), Column(name="risk_probability", type="number", unit="probability"),
                Column(name="urgency", type="number", unit="0-1"), Column(name="actionability", type="number", unit="0-1"), Column(name="prediction_id", type="string")]
        rows = []
        for i, r in enumerate(d.itertuples(index=False), 1):
            rows.append({"rank": i, **{c.name: _none(getattr(r, c.name)) for c in cols[1:]}})
        ev = [EvidenceRecord(evidence_class="prediction", metric="expected_shortfall_usd", value=round(float(x["expected_shortfall_usd"]), 2), unit="USD",
                             scope=scope.model_copy(update={"dealer_id": x["dealer_id"], "territory_id": None}), source_kind="synthetic",
                             data_build_id=a["data_build_id"], model_id=fid) for x in rows if x["expected_shortfall_usd"] is not None]
        warn = [f"ranking rule {PRIORITY_VERSION}: expected shortfall weighted by urgency and actionability; a documented rule, not a learned or causal score",
                "expected shortfall is downside exposure, not recoverable revenue; pipeline value is gross potential"]
        return _result(s, root, cols, rows, ev, warn)


def _demand(root: Path | None):
    a = paths.read_active(root)
    if not a or not a.get("demand_model_id"):
        raise ModelUnavailable("no demand model is published for this snapshot")
    d = (paths.data_root() if root is None else Path(root)) / "models" / a["demand_model_id"]
    try:
        verify_model_folder(d, a["data_build_id"])
    except CandidateError as exc:
        raise ModelUnavailable(str(exc))
    card = json.loads((d / "card.json").read_text())
    return a, d, card


def forecast_demand(scope: Scope, *, root: Path | None = None) -> ToolResult:
    """Unit demand by territory and product family for the 3 months after `as_of_date`, with 80% intervals."""
    if scope.dealer_id or scope.hp_band:
        raise ScopeError("demand is forecast by territory and product family: dealer_id and hp_band are not supported")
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
        cols = [Column(name="territory_id", type="string"), Column(name="product_family", type="string"), Column(name="month", type="date"),
                Column(name="horizon", type="integer"), Column(name="forecast_units", type="number", unit="units"),
                Column(name="low_80_units", type="number", unit="units"), Column(name="high_80_units", type="number", unit="units"),
                Column(name="seasonal_naive_units", type="number", unit="units"), Column(name="realized_units", type="number", unit="units")]
        rows, ev = [], []
        for r in d.sort_values(["territory_id", "product_family", "horizon"]).itertuples(index=False):
            row = {"territory_id": r.territory_id, "product_family": r.product_family, "month": pd.Timestamp(r.month).date(), "horizon": int(r.horizon),
                   "forecast_units": round(float(r.forecast_units), 2), "low_80_units": round(float(r.low_80_units), 2), "high_80_units": round(float(r.high_80_units), 2),
                   "seasonal_naive_units": round(float(r.seasonal_naive_units), 2), "realized_units": _none(r.units)}
            rows.append(row)
            sc = scope.model_copy(update={"territory_id": r.territory_id, "product_family": r.product_family, "period_start": row["month"],
                                          "period_end": (pd.Timestamp(row["month"]) + pd.offsets.MonthEnd(0)).date()})
            ev.append(EvidenceRecord(evidence_class="prediction", metric="forecast_units", value=row["forecast_units"], unit="units", scope=sc,
                                     source_kind="synthetic", data_build_id=a["data_build_id"], model_id=card["model_id"]))
        return _result(s, root, cols, rows, ev, [f"system {card['system']}; intervals are empirical validation residuals",
                                                 "retail unit demand (not manufacturer wholesale); realized units appear only for complete months"])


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
