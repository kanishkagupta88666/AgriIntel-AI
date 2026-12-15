"""Commercial action playbook (C10): ACT-03 and ACT-10 only. Policy is SYNTHETIC (config/playbook.json).

evaluate_action returns a feasibility the contract allows: `verified` only when every prerequisite is met and
no approval is open; a missing prerequisite is `conditional` or `infeasible`, never `verified`.
"""
import json
from datetime import date
from pathlib import Path

from contracts.models import Scope, ToolResult
from services.metrics import get_dealer_performance

PLAYBOOK = json.loads((Path(__file__).parents[1] / "config" / "playbook.json").read_text())
SUPPORTED = ("ACT-03", "ACT-10")


def judge(action_id: str, row: dict | None) -> dict:
    """Pure decision over one dealer-performance row (or None if the dealer has none)."""
    if action_id not in SUPPORTED:
        raise ValueError(f"{action_id} is not implemented; supported: {SUPPORTED}")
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
    if action_id == "ACT-03":
        if att is None:
            out.update(feasibility="conditional")
            out["reasons"].append("prerequisite missing: attainment is undefined (no non-zero retail target)")
        elif att >= threshold:
            out["reasons"].append(f"trigger not met: attainment {att:.3f} is not below {threshold}")
        else:
            out.update(feasibility="verified")
            out["reasons"].append(f"trigger met: attainment {att:.3f} is below {threshold}")
        return out
    if att is not None and att >= threshold:
        out.update(variant="monitor", feasibility="verified")
        out["reasons"].append(f"attainment {att:.3f} is at or above {threshold}: monitor")
    else:
        approvals = spec["variants"]["review_target"]["required_approvals"]
        out.update(variant="review_target", feasibility="conditional", unresolved_approvals=list(approvals))
        out["reasons"].append("attainment is undefined" if att is None else
                              f"attainment {att:.3f} is below {threshold}: review the target")
        out["reasons"].append("approval required before a target can change: " + ", ".join(approvals))
    return out


def evaluate_action(action_id: str, scope: Scope, *, root: Path | None = None) -> tuple[dict, ToolResult]:
    """Runs the metric service for the scope's dealer and judges the action. Returns (decision, source result)."""
    if scope.dealer_id is None:
        raise ValueError("evaluate_action needs scope.dealer_id")
    result = get_dealer_performance(scope, root=root)
    row = next((r for r in result.rows if r["dealer_id"] == scope.dealer_id), None)
    decision = judge(action_id, row)
    decision.update(dealer_id=scope.dealer_id, data_build_id=result.data_build_id,
                    window={"period_start": row["period_start"].isoformat(), "period_end": row["period_end"].isoformat()}
                    if row else None,
                    attainment=row.get("retail_attainment") if row else None,
                    evidence_ids=[e.evidence_id for e in result.evidence if e.scope.dealer_id == scope.dealer_id])
    return decision, result
