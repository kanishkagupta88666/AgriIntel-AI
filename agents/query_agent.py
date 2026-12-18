"""Query & Analytics agent: decides which metric and prediction tools the question needs and returns typed evidence.

It also answers follow-up requests from the recommendation agent for analytics that were not fetched first time.
"""
import re
from datetime import date

from fastmcp.exceptions import ToolError

from agents import charts
from agents.context_budget import relevance
from agents.model_config import EVIDENCE_RECORDS
from agents.playbook import PLAYBOOK
from agents.state import InvestigationState
from contracts.models import ChartSpec, Column, EvidenceRecord, ToolResult, TraceEvent
from mcp_server.client import ToolSession

WORST_N = 5
_MONEY_RANK = re.compile(r"shortfall|\bgap\b|financial|dollar|money|revenue at risk", re.I)
_SCORE_RANK = re.compile(r"\bpriority\b|ordering score|expected shortfall", re.I)
_RANK_LABEL = {"risk_probability": "miss-risk probability", "projected_shortfall_usd": "projected shortfall (USD)"}


def worst_dealers(result: ToolResult, n: int = WORST_N) -> list[dict]:
    """Lowest observed attainment first. Dealers with undefined attainment are listed separately, never ranked."""
    ranked = sorted((r for r in result.rows if r["retail_attainment"] is not None),
                    key=lambda r: r["retail_attainment"])
    return ranked[:n]


def rank_key(question: str) -> str | None:
    """The statistic the question asks to order by. None means the service's own priority score."""
    if _SCORE_RANK.search(question):
        return None
    return "projected_shortfall_usd" if _MONEY_RANK.search(question) else "risk_probability"


def ranking(pred: ToolResult, key: str, n: int = WORST_N) -> ToolResult:
    """Top n by the requested statistic, ordered over every dealer in scope before the limit is applied."""
    usable = [r for r in pred.rows if r[key] is not None]
    top = sorted(usable, key=lambda r: (-r[key], r["dealer_id"]))[:n]
    names = {r["dealer_id"] for r in top}
    skipped = len(pred.rows) - len(usable)
    notes = [f"ranked by {_RANK_LABEL[key]} over {len(usable)} dealers before taking the first {len(top)}"]
    if skipped:
        notes.append(f"{skipped} dealers have no usable {_RANK_LABEL[key]} (withheld or no target) and are not ranked")
    return pred.model_copy(update={
        "columns": [Column(name="rank", type="integer"), *pred.columns],
        "rows": [{"rank": i + 1, **r} for i, r in enumerate(top)],
        "evidence": [e for e in pred.evidence if e.scope.dealer_id in names],
        "warnings": [*pred.warnings, *notes]})


def verify_signal(dealer: str, results: dict[str, ToolResult]) -> tuple[str, TraceEvent]:
    """Does the observed record agree with the forecast? Deterministic, uses the playbook's attainment threshold."""
    threshold = PLAYBOOK["actions"]["ACT-03"]["trigger"]["threshold"]
    rows = results["get_dealer_performance"].rows
    att = next((r["retail_attainment"] for r in rows if r["dealer_id"] == dealer), None)
    pred = results.get("predict_dealer_risk")
    gap = pred.rows[0]["projected_shortfall_usd"] if pred and pred.rows else None
    if att is None or gap is None:
        outcome, text = "unavailable", "observed attainment or the forecast gap is missing, so the signal is unverified"
    elif (att < threshold) == (gap > 0):
        outcome = "corroborated"
        text = (f"observed attainment {att:.1%} (threshold {threshold:.0%}) agrees with the forecast direction "
                f"({'a shortfall' if gap > 0 else 'no shortfall'})")
    else:
        outcome = "not_corroborated"
        text = (f"observed attainment {att:.1%} (threshold {threshold:.0%}) does not agree with the forecast "
                f"({'a shortfall' if gap > 0 else 'no shortfall'}): review before acting")
    return f"{outcome}: {text}.", TraceEvent(tool="agent.verify_signal", duration_ms=0.0, arguments=dict( dealer=dealer, outcome=outcome,
                                         observed_attainment=None if att is None else round(att, 4)))


async def territory_attainment(session: ToolSession, scope) -> ToolResult:
    """Each territory's figures as the metric service computes them, over the dealer-performance window."""
    perf = await session.metric("get_dealer_performance", scope)
    start, end = (date.fromisoformat(str(perf.rows[0][k])) for k in ("period_start", "period_end"))
    rows, evidence, warnings, columns = [], [], [], {}
    for territory in sorted({r["territory_id"] for r in perf.rows}):
        one = scope.model_copy(update={"territory_id": territory, "period_start": start, "period_end": end})
        res = await session.metric("get_sales_metrics", one, grain="total")
        columns = {c.name: c for c in res.columns}
        rows += [{"territory_id": territory, **{k: r[k] for k in ("period_start", "period_end", "retail_revenue_usd",
                                                                  "target_retail_usd", "retail_attainment")}}
                 for r in res.rows]
        evidence += [e for e in res.evidence if e.metric == "retail_attainment"]
        warnings += [w for w in res.warnings if w not in warnings]
    rows.sort(key=lambda r: (r["retail_attainment"] is None, r["retail_attainment"] or 0, r["territory_id"]))
    return ToolResult(data_build_id=perf.data_build_id, rows=rows, evidence=evidence, warnings=warnings,
                      columns=[Column(name="territory_id", type="string"), *[columns[k] for k in (
                          "period_start", "period_end", "retail_revenue_usd", "target_retail_usd", "retail_attainment")]])


async def _follow_up(session: ToolSession, state: InvestigationState) -> dict:
    """Fetch what the recommendation agent asked for. A tool that cannot serve it is recorded, not fatal."""
    results, evidence = dict(state["results"]), list(state["evidence"])
    scope = state["scope"].model_copy(update={"dealer_id": state["subjects"][0]})
    limitations = []
    for tool in state["requests"]["analytics"]:
        try:
            res = results[tool] = await session.commercial(tool, scope, {"limit": 10})
            evidence += res.evidence[:10]
        except ToolError as e:
            limitations.append(f"{tool} could not be read: {str(e)[:120]}")
    return {"results": results, "evidence": evidence, "limitations": limitations,
            "requests": {**state["requests"], "analytics": []}}


async def query_agent(session: ToolSession, state: InvestigationState, progress=None) -> dict:
    if state.get("requests", {}).get("analytics"):
        return await _follow_up(session, state)
    intent, scope = state["intent"], state["scope"]
    scope = scope.model_copy(update={k: v for k, v in (("dealer_id", intent.dealer_id),
                                                       ("territory_id", intent.territory_id)) if v})
    results: dict[str, ToolResult] = {}
    evidence, chart, subjects, extra = [], [], [], {}
    investigating = intent.route == "investigation" and (intent.actions or not (
        intent.inventory or scope.product_family or scope.hp_band))
    if scope.dealer_id and scope.territory_id:  # both filters must hold: check before anything else runs
        check = await session.metric("get_dealer_performance", scope)
        if not any(r["dealer_id"] == scope.dealer_id for r in check.rows):
            reason = f"Dealer {scope.dealer_id} is not in territory {scope.territory_id}: change one of the filters."
            return {"scope": scope, "route": "abstain", "abstain_reason": reason, "sufficient": False}
    if intent.tool == "territory_attainment":
        tool = intent.tool
        res = results[tool] = await territory_attainment(session, scope)
        evidence = res.evidence
        chart = [ChartSpec(chart_type="bar", result_ref=tool, x="territory_id", y=["retail_attainment"],
                           title=f"Retail attainment by territory, {_window(res.rows)} (observed, synthetic)")]
    elif intent.tool:
        tool = intent.tool
        res = results[tool] = await session.commercial(tool, scope, dict(intent.arguments))
        evidence = _most_relevant(res.evidence, state["question"])
        chart = charts.tool_charts(tool, res)
        if tool == "query_metrics":
            chart = charts.pipeline_chart(res)
        if tool == "find_growth_opportunities":
            chart = charts.growth_charts(results)
        if tool == "get_action_outcomes":
            chart = charts.outcome_chart(results)
    elif intent.inventory:
        tool = "get_inventory_health"
        results[tool] = await session.metric(tool, scope)
        evidence = results[tool].evidence[:30]
        chart = charts.inventory_charts(results)
    elif intent.series and not intent.predictive:
        tool = "get_sales_metrics"
        res = results[tool] = await session.metric(tool, scope, grain="month")
        evidence = res.evidence[-36:]
        if res.rows:
            chart = [ChartSpec(chart_type="line", result_ref=tool, x="period_start",
                               y=["retail_revenue_usd", "target_retail_usd"],
                               title=f"Retail sales and target by month, {res.rows[0]['period_start']} to "
                                     f"{res.rows[-1]['period_end']} (synthetic data)")]
    elif investigating:
        tool = "investigation"
        key = None
        if intent.dealer_id or scope.dealer_id:
            focus = intent.dealer_id or scope.dealer_id
        else:
            key = rank_key(state["question"])
            if key:
                ranked = results["ranking"] = ranking(await session.metric("predict_dealer_risk", scope), key)
            else:
                ranked = results["rank_risks"] = await session.metric("rank_risks", scope, limit=WORST_N)
            focus = ranked.rows[0]["dealer_id"] if ranked.rows else None
            if focus:
                chart.append(charts.rank_chart(ranked, key))
        if focus is None:
            return {"scope": scope, "results": results, "sufficient": False}
        one = scope.model_copy(update={"dealer_id": focus})
        subjects = [focus]
        # observed first: an unknown dealer or unsupported scope fails here, visibly
        results["get_dealer_performance"] = await session.metric("get_dealer_performance", one)
        results["get_inventory_health"] = await session.metric("get_inventory_health", one)
        if progress:
            progress("forecast", "")
        try:  # a refusal (no model for this date) leaves an observed-only investigation that says so
            pred = results["predict_dealer_risk"] = await session.metric("predict_dealer_risk", one)
            if pred.rows and pred.rows[0]["risk_probability"] is not None:
                why = results["explain_prediction"] = await session.explain(pred.rows[0]["prediction_id"], top=5)
                # base value and margin are totals, not effects: they stay in the full result, off the chart
                results["attribution_features"] = why.model_copy(update={"rows": [
                    r for r in why.rows if r["feature"] not in ("(base value)", "(margin)")]})
                chart.append(ChartSpec(chart_type="shap", result_ref="attribution_features", x="feature",
                                       y=["contribution_logodds"], title=f"Model feature contributions for "
                                       f"{focus} (log-odds; base value and margin listed separately; not causes)"))
        except ToolError as e:
            extra["unavailable"] = f"model forecast unavailable: {str(e)[:160]}"
        chart += charts.forecast_charts(results) + charts.inventory_charts(results)
        seen: dict[str, EvidenceRecord] = {}
        for res in results.values():
            for e in res.evidence:
                if e.scope.dealer_id == focus:
                    seen.setdefault(e.evidence_id, e)
        evidence = list(seen.values())
        extra["signal"], event = verify_signal(focus, results)
        session.trace.append(event)
    elif intent.predictive:
        # Verified models. Projected shortfall is the money; risk probability is the chance; never mixed.
        if intent.dealer_id or scope.dealer_id:
            pred = results["predict_dealer_risk"] = await session.metric("predict_dealer_risk", scope)
            tool = "predict_dealer_risk"
            subjects = [intent.dealer_id or scope.dealer_id]
            results["get_dealer_performance"] = await session.metric("get_dealer_performance", scope)
            chart = charts.forecast_charts(results)
        else:
            key = rank_key(state["question"])
            if key:
                tool = "ranking"
                ranked = results[tool] = ranking(await session.metric("predict_dealer_risk", scope), key)
            else:
                tool = "rank_risks"
                ranked = results[tool] = await session.metric(tool, scope, limit=WORST_N)
            subjects = [r["dealer_id"] for r in ranked.rows]
            chart = [charts.rank_chart(ranked, key)] if ranked.rows else []
            results["get_dealer_performance"] = await session.metric("get_dealer_performance", scope)
        keep = set(subjects)
        for res in results.values():
            evidence += [e for e in res.evidence if e.scope.dealer_id in keep]
    else:
        tool = "get_dealer_performance"
        results[tool] = await session.metric(tool, scope)
        dealer = intent.dealer_id or scope.dealer_id
        subjects = [dealer] if dealer else [r["dealer_id"] for r in worst_dealers(results[tool])]
        keep = set(subjects)
        evidence = [e for e in results[tool].evidence if e.scope.dealer_id in keep]
        chart = [ChartSpec(chart_type="bar", result_ref=tool, x="dealer_id", y=["retail_attainment"],
                           title=f"Retail attainment by dealer, {_window(results[tool].rows)} (observed, synthetic)")]
    return {"scope": scope, "results": results, "evidence": evidence, "subjects": subjects, "charts": chart,
            # an empty list from a commercial tool is an answer ("none found"), not missing data
            "sufficient": bool(evidence) or bool(intent.tool), "tool_name": tool, **extra}


def _most_relevant(evidence: list[EvidenceRecord], question: str) -> list[EvidenceRecord]:
    """A bounded hand-off in the tool's order. When it must be cut, records the question names are kept first."""
    if len(evidence) <= EVIDENCE_RECORDS:
        return evidence
    score = [relevance(f"{e.metric} {e.scope.dealer_id} {e.scope.territory_id} {e.scope.product_family}", question)
             for e in evidence]
    keep = set(sorted(range(len(evidence)), key=lambda i: (-score[i], i))[:EVIDENCE_RECORDS])
    return [e for i, e in enumerate(evidence) if i in keep]


def _window(rows: list[dict]) -> str:
    return f"{rows[0]['period_start']} to {rows[0]['period_end']}" if rows else "no period"
