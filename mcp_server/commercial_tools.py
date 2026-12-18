"""Thin compositions behind the commercial MCP tools. No metric is defined here.

The commercial and opportunity services exist only in the reviewed v2 runtime (AGRIINTEL_RUNTIME). Without it
those tools fail with a clear message instead of returning a stand-in.
"""
import json
import os
from pathlib import Path
import sqlite3
from datetime import date

from contracts.models import Column, EvidenceRecord, Scope, ToolResult
from database import paths
from services import metrics

# Consolidation puts v2 modules in the product tree too. Import them only after
# runtime.activate() selected the independently validated analytical checkout.
if os.environ.get("AGRIINTEL_RUNTIME") and paths.CHECKOUT_ROOT == Path(os.environ["AGRIINTEL_RUNTIME"]).resolve():
    from services import commercial, opportunities
else:
    commercial = opportunities = None

GROWTH_TYPES = ("replacement", "ptx", "winback", "aftermarket", "all")
# metric -> (source column, how it is served)
QUERY_METRICS = {"retail_revenue": "retail_revenue_usd", "wholesale_revenue": "wholesale_revenue_usd",
                 "target_attainment": "retail_attainment", "inventory_units": "units_on_hand",
                 "aged_inventory": "aged_units", "crm_conversion": "win_rate_closed_12m",
                 "open_opportunities": "open_opportunities", "allocation_review": "gap_units"}


class Unavailable(RuntimeError):
    """The reviewed runtime that provides this service is not configured."""


def _need(module):
    if module is None:
        raise Unavailable("this tool needs the reviewed v2 runtime (AGRIINTEL_RUNTIME) and its published models")
    return module


def forecast_demand(scope: Scope) -> ToolResult:
    return _need(commercial).forecast_demand(scope)


def compare_dealers(scope: Scope, dealer_ids: list[str] | None = None) -> ToolResult:
    return _need(commercial).compare_dealers(scope, dealer_ids)


def simulate_scenario(scope: Scope, price_change_pct: float = 0.0, rate_change_points: float = 0.0) -> ToolResult:
    if not (-15 <= price_change_pct <= 15 and -3 <= rate_change_points <= 3):
        raise ValueError("price_change_pct must be within +/-15 and rate_change_points within +/-3")
    return _need(opportunities).simulate_scenario(scope, price_change_pct, rate_change_points)


def find_trade_candidates(scope: Scope, limit: int = 20) -> ToolResult:
    """Proposals in the scope. A dealer scope keeps trades where the dealer gives or receives."""
    service = _need(opportunities)
    result = service.find_trade_candidates(scope.model_copy(update={"dealer_id": None}), 1000)
    rows = [r for r in result.rows if scope.dealer_id is None
            or scope.dealer_id in (r["from_dealer_id"], r["to_dealer_id"])][:limit]
    evidence = [EvidenceRecord(evidence_class="hypothesis", metric=f"expected_benefit_usd:{r['unit_id']}",
                               value=round(float(r["expected_benefit_usd"]), 2), unit="USD", scope=scope,
                               source_kind="synthetic", data_build_id=result.data_build_id,
                               model_id=result.evidence[0].model_id if result.evidence else None) for r in rows]
    return result.model_copy(update={"rows": rows, "evidence": evidence})


def find_growth_opportunities(opportunity_type: str, scope: Scope, limit: int = 20) -> ToolResult:
    if opportunity_type not in GROWTH_TYPES:
        raise ValueError(f"opportunity_type must be one of {GROWTH_TYPES}")
    service = _need(opportunities)
    if opportunity_type == "winback":
        return service.list_inactive_customers(scope, limit)
    if opportunity_type == "all":
        return service.list_growth_opportunities(scope, limit)
    return service.list_scores(scope, opportunity_type, limit)


def _allocation(scope: Scope, limit: int) -> ToolResult:
    """Dealer-family rows the reviewed allocation service flags, shortest first. A review list, not an order."""
    result = _need(opportunities).review_allocation(scope, None)
    flagged = [r for r in result.rows if r["flag"] in ("short", "surplus")]
    model = result.evidence[0].model_id if result.evidence else None
    evidence = [EvidenceRecord(evidence_class="prediction", metric=f"gap_units:{r['product_family']}",
                               value=round(float(r["gap_units"]), 2), unit="units", source_kind="synthetic",
                               scope=scope.model_copy(update={"dealer_id": r["dealer_id"]}), model_id=model,
                               data_build_id=result.data_build_id) for r in flagged[:limit]]
    short = sum(r["flag"] == "short" for r in flagged)
    return result.model_copy(update={"rows": flagged[:limit], "evidence": evidence, "warnings": [
        f"{short} dealer-family rows are short and {len(flagged) - short} in surplus, of {len(result.rows)} reviewed; "
        f"{min(limit, len(flagged))} listed, shortest first", *result.warnings]})


def query_metrics(metric: str, scope: Scope, grain: str = "dealer", limit: int = 100) -> ToolResult:
    """Governed, read-only selection of one metric the services already compute. No SQL text is accepted."""
    if metric not in QUERY_METRICS:
        raise ValueError(f"metric {metric!r} is not governed here; supported: {sorted(QUERY_METRICS)}")
    column = QUERY_METRICS[metric]
    if metric in ("crm_conversion", "open_opportunities"):
        result = _need(commercial).get_crm_stage_metrics(scope)
        rows = [r for r in result.rows if r["metric"] == column]
        return result.model_copy(update={"rows": rows, "evidence": [e for e in result.evidence if e.metric == column]})
    if metric == "allocation_review":
        return _allocation(scope, limit)
    if column in ("units_on_hand", "aged_units"):
        if grain not in ("dealer", "family"):
            raise ValueError("inventory metrics are served by grain 'dealer' or 'family'")
        result = metrics.get_inventory_health(scope)
        key = "dealer_id" if grain == "dealer" else "product_family"
        totals: dict[str, int] = {}
        for r in result.rows:
            totals[r[key]] = totals.get(r[key], 0) + r[column]
        rows = [{key: k, column: v} for k, v in sorted(totals.items(), key=lambda kv: (-kv[1], kv[0]))[:limit]]
        columns = [Column(name=key, type="string"), Column(name=column, type="integer", unit="units")]
        evidence = [EvidenceRecord(evidence_class="observation", metric=column, value=r[column], unit="units",
                                   scope=scope.model_copy(update={"dealer_id": r[key]} if grain == "dealer"
                                                          else {"product_family": r[key]}),
                                   source_kind="synthetic", data_build_id=result.data_build_id) for r in rows[:50]]
        return ToolResult(data_build_id=result.data_build_id, columns=columns, rows=rows, evidence=evidence,
                          warnings=result.warnings)
    if grain in ("month", "quarter"):
        result = metrics.get_sales_metrics(scope, grain=grain)
        keys = ["period_start", "period_end"]
    elif grain == "dealer":
        result = metrics.get_dealer_performance(scope)
        keys = ["dealer_id", "territory_id", "period_start", "period_end"]
    else:
        raise ValueError("sales metrics are served by grain 'dealer', 'month' or 'quarter'")
    keep = [*keys, column]
    rows = [{k: r[k] for k in keep} for r in result.rows][-limit if grain != "dealer" else 0:][:limit]
    return result.model_copy(update={"columns": [c for c in result.columns if c.name in keep], "rows": rows,
                                     "evidence": [e for e in result.evidence if e.metric == column][:50]})


def get_action_outcomes(scope: Scope, limit: int = 20) -> ToolResult:
    """Recorded before/after observations of simulated actions, read-only from the decision store."""
    active = paths.read_active() or {}
    build = active.get("data_build_id", "unknown")
    cols = [Column(name=n, type=t) for n, t in (
        ("proposal_id", "string"), ("action_id", "string"), ("subject_ids", "string"), ("metric", "string"),
        ("baseline_value", "number"), ("follow_up_value", "number"), ("unit", "string"), ("observed_on", "date"))]
    warnings = ["simulated before/after observations with no comparison group: not evidence of uplift"]
    store = paths.data_root() / "ops" / "ops.sqlite"
    rows = []
    if store.exists():
        con = sqlite3.connect(f"file:{store}?mode=ro", uri=True)
        try:
            found = con.execute(
                "SELECT o.proposal_id, d.recommendation_json, o.metric, o.baseline_value, o.follow_up_value, o.unit, "
                "o.observed_on FROM outcomes o JOIN decisions d ON d.seq = (SELECT max(seq) FROM decisions "
                "WHERE proposal_id = o.proposal_id) ORDER BY o.seq DESC").fetchall()
        finally:
            con.close()
        for proposal, recommendation, metric, before, after, unit, observed in found:
            rec = json.loads(recommendation)
            if date.fromisoformat(observed[:10]) > scope.as_of_date:
                continue
            if scope.dealer_id and scope.dealer_id not in rec["subject_ids"]:
                continue
            rows.append({"proposal_id": proposal, "action_id": rec["action_id"],
                         "subject_ids": ",".join(rec["subject_ids"]), "metric": metric, "baseline_value": before,
                         "follow_up_value": after, "unit": unit, "observed_on": date.fromisoformat(observed[:10])})
    if not rows:
        warnings.append("no action outcome has been recorded for this scope and date")
    return ToolResult(data_build_id=build, columns=cols, rows=rows[:limit], warnings=warnings)
