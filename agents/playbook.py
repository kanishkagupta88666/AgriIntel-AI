"""Commercial action playbook (C10): ACT-01 to ACT-10. Policy is SYNTHETIC (config/playbook.json).

evaluate_action returns a feasibility the contract allows: `verified` only when every prerequisite is met and
no approval is open; a missing prerequisite is `conditional` or `infeasible`, never `verified`.

ACT-01, 02 and 04 to 09 need facts this system does not hold (consent, an allocation window, margin and budget,
customer eligibility). With a qualifying opportunity they are therefore at best `conditional`; without one they are
`infeasible`; and where their source cannot be read they are `conditional` and marked `checked: false`.
"""
import json
from datetime import date
from pathlib import Path

from contracts.models import Scope, ToolResult
from mcp_server import commercial_tools as tools
from services.metrics import (ModelUnavailable, ScopeError, get_dealer_performance, get_inventory_health,
                              predict_dealer_risk)

PLAYBOOK = json.loads((Path(__file__).parents[1] / "config" / "playbook.json").read_text())
SUPPORTED = tuple(PLAYBOOK["actions"])


# Commercial trigger (assumption), configured apart from the model's own classification threshold.
RISK_THRESHOLD = PLAYBOOK["actions"]["ACT-03"]["trigger"]["forecast_risk_threshold"]


def _forecast_trigger(pred: dict | None) -> bool:
    return bool(pred and pred.get("risk_probability") is not None and pred["risk_probability"] >= RISK_THRESHOLD
                and (pred.get("projected_shortfall_usd") or 0) > 0)


def judge(action_id: str, row: dict | None, pred: dict | None = None) -> dict:
    """Pure decision over one dealer-performance row (or None if the dealer has none) and, optionally, the
    dealer's model prediction. Either an observed attainment below the threshold or a forecast trigger
    (risk >= 0.5 with a positive projected shortfall) counts as a trigger; the basis is reported."""
    if action_id not in ("ACT-03", "ACT-10"):
        raise ValueError(f"{action_id} is not judged from dealer performance; use evaluate_action")
    spec = PLAYBOOK["actions"][action_id]
    threshold = spec["trigger"]["threshold"] if action_id == "ACT-03" else spec["threshold"]
    out = {"action_id": action_id, "playbook_version": PLAYBOOK["playbook_version"], "variant": None,
           "feasibility": "infeasible", "reasons": [], "unresolved_approvals": [], "owner_role": spec["owner_role"],
           "outcome_metric": spec["outcome_metric"], "outcome_horizon_days": spec["outcome_horizon_days"],
           "threshold": threshold, "policy_label": PLAYBOOK["label"]}
    if row is None:
        out["reasons"].append("prerequisite missing: the dealer has no performance row in the window")
        return out
    att = row.get("retail_attainment")
    forecast = _forecast_trigger(pred)
    out["trigger_basis"] = [b for b, hit in (("observed_attainment", att is not None and att < threshold),
                                             ("model_forecast", forecast)) if hit]
    if action_id == "ACT-03":
        # Prerequisite first: a forecast trigger never stands in for a defined, positive target.
        if att is None or ("target_retail_usd" in row and not (row["target_retail_usd"] or 0) > 0):
            out.update(feasibility="conditional")
            out["reasons"].append("prerequisite missing: attainment is undefined (no non-zero retail target)")
        elif not out["trigger_basis"]:
            out["reasons"].append(f"trigger not met: attainment {att:.3f} is not below {threshold} and no forecast trigger")
        else:
            out.update(feasibility="verified")
            out["reasons"].append("trigger met by " + " and ".join(out["trigger_basis"])
                + f": attainment {att:.3f} vs {threshold}"
                + (f"; model risk {pred['risk_probability']:.2f}, projected shortfall ${pred['projected_shortfall_usd']:,.0f}"
                   if forecast else ""))
        return out
    if att is not None and att >= threshold and not forecast:
        out.update(variant="monitor", feasibility="verified")
        out["reasons"].append(f"attainment {att:.3f} is at or above {threshold} and no forecast trigger: monitor")
    else:
        approvals = spec["variants"]["review_target"]["required_approvals"]
        out.update(variant="review_target", feasibility="conditional", unresolved_approvals=list(approvals))
        out["reasons"].append("attainment is undefined" if att is None else
                              f"attainment {att:.3f} vs {threshold}" + (", model forecast trigger" if forecast else "")
                              + ": review the target")
        out["reasons"].append("approval required before a target can change: " + ", ".join(approvals))
    return out


def _evaluate_performance(action_id: str, scope: Scope, *, root: Path | None = None) -> tuple[dict, ToolResult]:
    """Runs the metric service for the scope's dealer and judges the action. Returns (decision, source result)."""
    if scope.dealer_id is None:
        raise ValueError("evaluate_action needs scope.dealer_id")
    # The triggers are defined on the last 3 complete months: a caller's custom period must not change the test.
    scope = scope.model_copy(update={"period_start": None, "period_end": None})
    result = get_dealer_performance(scope, root=root)
    row = next((r for r in result.rows if r["dealer_id"] == scope.dealer_id), None)
    try:
        pred_result = predict_dealer_risk(scope, root=root)
        pred = next((r for r in pred_result.rows if r["dealer_id"] == scope.dealer_id), None)
        # The trigger needs a forecast for a later window, from the model: not a fallback baseline or a past one.
        if pred and (pred["window_start"] <= scope.as_of_date or any(
                e.evidence_class != "prediction" for e in pred_result.evidence
                if e.scope.dealer_id == scope.dealer_id and e.metric == "projected_shortfall_usd")):
            pred = None
    except Exception:  # no model for this snapshot or date: judge on observed data only, and say so
        pred_result, pred = None, None
    decision = judge(action_id, row, pred)
    decision["model_considered"] = pred is not None
    decision.update(dealer_id=scope.dealer_id, data_build_id=result.data_build_id,
                    window={"period_start": row["period_start"].isoformat(), "period_end": row["period_end"].isoformat()}
                    if row else None,
                    attainment=row.get("retail_attainment") if row else None,
                    evidence_ids=[e.evidence_id for e in result.evidence if e.scope.dealer_id == scope.dealer_id]
                    + ([e.evidence_id for e in pred_result.evidence if e.scope.dealer_id == scope.dealer_id]
                       if pred is not None else []))
    return decision, result


def _opportunity(action_id: str, scope: Scope) -> tuple[ToolResult, list[dict], str]:
    """The rows that would justify an opportunity action for one dealer, and what they are."""
    if action_id == "ACT-01":
        res = tools.find_trade_candidates(scope, 50)
        return res, res.rows, "voluntary trade candidates involving the dealer (costs and distances are assumptions)"
    if action_id == "ACT-02":
        res = tools._need(tools.opportunities).review_allocation(scope, 100)
        rows = [r for r in res.rows if r["flag"] in ("short", "surplus")]
        return res, rows, "families flagged short or surplus (territory forecast split by sales share)"
    if action_id == "ACT-05":
        res = tools._need(tools.commercial).get_crm_stage_metrics(scope)
        rows = [r for r in res.rows if r["metric"] == "open_opportunities" and r["value"]]
        return res, rows, "CRM stages with open opportunities"
    kind = {"ACT-06": "replacement", "ACT-07": "ptx", "ACT-08": "winback", "ACT-09": "aftermarket"}[action_id]
    res = tools.find_growth_opportunities(kind, scope, 50)
    if kind != "ptx":  # PTx is a compatibility rule with no likelihood; scored lists drop inputs unlike training
        return res, [r for r in res.rows if r.get("applicability") != "material_ood"], f"{kind} review candidates"
    return res, res.rows, "compatible PTx upgrade candidates"


def evaluate_action(action_id: str, scope: Scope, *, root: Path | None = None) -> tuple[dict, ToolResult]:
    """Judge one action for the scope's dealer. Returns (decision, source result)."""
    if action_id not in SUPPORTED:
        raise ValueError(f"{action_id} is not in the playbook; supported: {SUPPORTED}")
    if action_id in ("ACT-03", "ACT-10"):
        return _evaluate_performance(action_id, scope, root=root)
    if scope.dealer_id is None:
        raise ValueError("evaluate_action needs scope.dealer_id")
    spec = PLAYBOOK["actions"][action_id]
    scope = scope.model_copy(update={"period_start": None, "period_end": None, "territory_id": None})
    performance = get_dealer_performance(scope, root=root)  # also rejects an unknown dealer
    out = {"action_id": action_id, "playbook_version": PLAYBOOK["playbook_version"], "variant": None,
           "feasibility": "conditional", "reasons": [], "unresolved_approvals": list(spec["required_approvals"]),
           "owner_role": spec["owner_role"], "outcome_metric": spec["outcome_metric"],
           "outcome_horizon_days": spec["outcome_horizon_days"], "threshold": None, "trigger_basis": [],
           "policy_label": PLAYBOOK["label"], "dealer_id": scope.dealer_id, "model_considered": False,
           "window": None, "attainment": None, "data_build_id": performance.data_build_id, "evidence_ids": [],
           "checked": True}
    if action_id == "ACT-04":  # eligibility signal comes from observed performance and stock age
        row = next((r for r in performance.rows if r["dealer_id"] == scope.dealer_id), {})
        att = row.get("retail_attainment")
        aged = sum(r["aged_units"] for r in get_inventory_health(scope, root=root).rows)
        if not ((att is not None and att < PLAYBOOK["actions"]["ACT-10"]["threshold"]) or aged):
            out.update(feasibility="infeasible", unresolved_approvals=[])
            out["reasons"].append("no eligible segment: attainment is not below threshold and no stock is aged")
        else:
            out["reasons"].append(f"{aged} aged units and attainment "
                                  f"{'undefined' if att is None else format(att, '.1%')}; margin and budget are not held")
        out["evidence_ids"] = [e.evidence_id for e in performance.evidence if e.scope.dealer_id == scope.dealer_id]
        return out, performance
    try:
        result, rows, what = _opportunity(action_id, scope)
    except (tools.Unavailable, ModelUnavailable, ScopeError, FileNotFoundError) as e:
        out["checked"] = False
        out["reasons"].append(f"prerequisites cannot be checked: {str(e)[:120]}")
        return out, performance
    out["data_build_id"] = result.data_build_id
    if not rows:
        out.update(feasibility="infeasible", unresolved_approvals=[])
        out["reasons"].append(f"no {what}")
        return out, result
    out["reasons"].append(f"{len(rows)} {what}; still unconfirmed: {', '.join(spec['required_approvals'])}")
    out["evidence_ids"] = [e.evidence_id for e in result.evidence][:6] \
        or [e.evidence_id for e in performance.evidence if e.scope.dealer_id == scope.dealer_id]
    return out, result
