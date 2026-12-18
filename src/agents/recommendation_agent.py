"""Commercial Recommendation agent: which actions the findings make relevant, whether each is possible, and what
is still missing.

It consumes the other agents' evidence, asks once for analytics or context it lacks, and compares alternatives.
Feasibility comes only from the deterministic playbook through `evaluate_action`. Nothing is authorised or run.
"""
from agents.context_agent import TOPICS
from agents.playbook import PLAYBOOK, SUPPORTED
from agents.state import InvestigationState
from contracts.models import Column, EvidenceRecord, ToolResult
from mcp_server.client import ToolSession

_RANK = {"verified": 0, "conditional": 1, "infeasible": 2}
# performance review comes first among equals
_ORDER = {a: i for i, a in enumerate(("ACT-03", "ACT-10", "ACT-01", "ACT-02"))}


def decision_line(d: dict) -> str:
    return (f"{d['action_id']} for {d['dealer_id']} is {d['feasibility']}; {' '.join(d['reasons'])}; owner "
            f"{d['owner_role']}; unresolved approvals: {', '.join(d['unresolved_approvals']) or 'none'}.")


def signals(state: InvestigationState) -> dict[str, str]:
    """Why an action is worth comparing for this dealer, read from the query agent's results."""
    results, out = state.get("results", {}), {}
    perf = results.get("get_dealer_performance")
    threshold = PLAYBOOK["actions"]["ACT-03"]["trigger"]["threshold"]
    if perf and perf.rows and (att := perf.rows[0].get("retail_attainment")) is not None and att < threshold:
        for a in ("ACT-03", "ACT-10", "ACT-04"):
            out[a] = f"observed attainment {att:.1%} is below {threshold:.0%}"
    inv = results.get("get_inventory_health")
    aged = sum(r["aged_units"] for r in inv.rows) if inv else 0
    if aged:
        out["ACT-01"] = f"{aged} aged units in stock"
        out["ACT-04"] = f"{aged} aged units in stock"
    why = results.get("attribution_features")
    if why and any("pipe" in r["feature"] for r in why.rows[:3]):
        out["ACT-05"] = "pipeline value is among the largest model attributions"
    return out


def _potential(action_id: str, results: dict[str, ToolResult]) -> float | None:
    """Money a tool attaches to the opportunity. Only trade candidates carry one; it is a hypothesis."""
    trades = results.get("find_trade_candidates")
    if action_id != "ACT-01" or not (trades and trades.rows):
        return None
    return round(sum(float(r["expected_benefit_usd"]) for r in trades.rows), 2)


def _assess(state: InvestigationState, decisions: list[dict]) -> tuple[list[dict], ToolResult]:
    results, why = state["results"], signals(state)
    pred = results.get("predict_dealer_risk")
    exposure = pred.rows[0]["projected_shortfall_usd"] if pred and pred.rows else None
    ordered = sorted(decisions, key=lambda d: (not d.get("checked", True), _RANK[d["feasibility"]],
                                               d["action_id"] not in why, _ORDER.get(d["action_id"], 9), d["action_id"]))
    rows = [{"action_id": d["action_id"], "feasibility": d["feasibility"] if d.get("checked", True) else "not checked",
             "relevance": why.get(d["action_id"], ""), "projected_exposure_usd": exposure,
             "supported_potential_usd": _potential(d["action_id"], results),
             "unresolved_approvals": ", ".join(d["unresolved_approvals"]), "owner_role": d["owner_role"]}
            for d in ordered]
    columns = [Column(name="action_id", type="string"), Column(name="feasibility", type="string"),
               Column(name="relevance", type="string"), Column(name="projected_exposure_usd", type="number", unit="USD"),
               Column(name="supported_potential_usd", type="number", unit="USD"),
               Column(name="unresolved_approvals", type="string"), Column(name="owner_role", type="string")]
    build = results["get_dealer_performance"].data_build_id
    return ordered, ToolResult(data_build_id=build, columns=columns, rows=rows, warnings=[
        "exposure is the model's projected shortfall for the dealer, not money any one action recovers",
        "potential is a hypothesis from the source tool, never incremental revenue"])


async def recommendation_agent(session: ToolSession, state: InvestigationState) -> dict:
    subject, intent = state["subjects"][0], state["intent"]
    first = not state.get("decisions")
    scope = state["scope"].model_copy(update={"dealer_id": subject})
    decisions = state.get("decisions") or [await session.evaluate_action(a, scope) for a in intent.actions or SUPPORTED]
    ordered, table = _assess(state, decisions)
    # an action that could not be checked is never chosen
    chosen = next((d for d in ordered if d.get("checked", True)), None)
    out = {"decisions": ordered, "chosen": chosen, "results": {**state["results"], "action_assessment": table},
           "policy_evidence": [EvidenceRecord(
               evidence_class="synthetic_policy", source_kind="assumption", metric=f"policy:{d['action_id']}",
               value=d.get("threshold"), scope=scope, data_build_id=table.data_build_id)
               for d in ordered if d.get("checked", True) and d["feasibility"] != "infeasible"]}
    if first and not intent.actions:  # ask once for what the findings make relevant and nobody has fetched yet
        possible = {d["action_id"] for d in ordered if d["feasibility"] != "infeasible" and d.get("checked", True)}
        why = signals(state)
        analytics = ["find_trade_candidates"] if "ACT-01" in possible and "ACT-01" in why else []
        context = [a for a in TOPICS if a in why][:2]
        out["requests"] = {"analytics": analytics, "context": context}
    else:  # a request already made and not yet served stays; nothing new is asked
        out["requests"] = {"analytics": [], "context": state.get("requests", {}).get("context", [])}
    return out
