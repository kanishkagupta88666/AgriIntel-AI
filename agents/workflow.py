"""Copilot entry point (C7): investigate(question, scope, incident_id) -> InvestigationResult.

Three runtime agents inside one LangGraph (README section 12):
  Query & Analytics        resolves the dealer or territory, calls the metric tools, picks a chart
  Context & Research       retrieves dated public passages (refined from the verified findings when investigating)
  Commercial Recommendation evaluates playbook actions ACT-03 and ACT-10 through evaluate_action
Routes: knowledge, data, investigation, abstain. Numbers and citations are checked by a deterministic validator,
with at most MAX_RETRIES regenerations. `mode` is "llm" only when Gemini wrote an answer that passed validation;
otherwise the labelled deterministic evidence report is returned. Nothing here fabricates a number.

Containment: actions and approval states are rendered by code, never by the model, and are withheld after a failed
validation or a model failure. A refused request calls no tool. A tool failure or a missed deadline gives a
NOT ANSWERED result with the trace kept.
"""
import asyncio
import json
import os
import re
import time
import uuid
from pathlib import Path
from typing import Awaitable, Callable

from fastmcp.exceptions import ToolError
from langgraph.graph import END, START, StateGraph

from agents.entailment import INSTRUCTION, attributed, is_commercial_approval, sentences
from agents.llm import Answer, LlmMeta, generate_answer, llm_available
from agents.playbook import PLAYBOOK, SUPPORTED
from agents.router import parse
from agents.state import InvestigationState
from agents.validator import check_claims, check_structure, statement, validate_answer
from contracts.models import (ChartSpec, Column, EvidenceRecord, InvestigationResult, Recommendation, Scope, ToolResult,
                              TraceEvent, ValidationResult)
from mcp_server.client import ToolSession, ToolTimeout, TransportError, get_service

MAX_RETRIES = 2
WORST_N = 5
DEADLINE_S = 75.0          # below the product adapter's 90 s, which abandons the thread without cancelling it
GENERATE_TIMEOUT_S = 45.0
MIN_ATTEMPT_S = 1.0        # do not start a generation with less time than this left
_WARNING = re.compile(r"fallback|withheld|applicab|unlike the training|in-sample|validation windows|no usable target|"
                      r"not assessed", re.I)
_MONEY_RANK = re.compile(r"shortfall|\bgap\b|financial|dollar|money|revenue at risk", re.I)
_SCORE_RANK = re.compile(r"\bpriority\b|ordering score|expected shortfall", re.I)
_RANK_LABEL = {"risk_probability": "miss-risk probability", "projected_shortfall_usd": "projected shortfall (USD)"}
Generate = Callable[..., Awaitable[tuple[Answer, LlmMeta]]]
Progress = Callable[[str, str], None]


def _event(tool: str, started: float, error: str | None = None, **args) -> TraceEvent:
    return TraceEvent(tool=tool, arguments=args, duration_ms=round((time.perf_counter() - started) * 1000, 1),
                      error=error)


_KIND = {"observation": "observed result", "prediction": "PROVISIONAL MODEL FORECAST, not an observed result",
         "attribution": "model attribution (contribution to the model's log-odds), not a real-world cause",
         "synthetic_policy": "synthetic target or planning rule, not an observation"}


def _fact_line(e: EvidenceRecord) -> str:
    return (f"[{e.evidence_id}] STATEMENT: {statement(e)} (metric {e.metric}; "
            f"{_KIND.get(e.evidence_class, e.evidence_class)}; synthetic data, build {e.data_build_id}"
            f"{', model ' + e.model_id if e.model_id else ''})")


def _worst_dealers(result: ToolResult, n: int = WORST_N) -> list[dict]:
    """Lowest observed attainment first. Dealers with undefined attainment are listed separately, never ranked."""
    ranked = sorted((r for r in result.rows if r["retail_attainment"] is not None),
                    key=lambda r: r["retail_attainment"])
    return ranked[:n]


def _rank_key(question: str) -> str | None:
    """The statistic the question asks to order by. None means the service's own priority score."""
    if _SCORE_RANK.search(question):
        return None
    return "projected_shortfall_usd" if _MONEY_RANK.search(question) else "risk_probability"


def _ranking(pred: ToolResult, key: str, n: int = WORST_N) -> ToolResult:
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


def _rank_chart(res: ToolResult, key: str) -> ChartSpec:
    window = f"{res.rows[0]['window_start']} to {res.rows[0]['window_end']}" if res.rows else "next 3 months"
    return ChartSpec(chart_type="bar", result_ref="ranking" if key else "rank_risks", x="dealer_id",
                     y=[key or "projected_shortfall_usd"], forecast_columns=[key or "projected_shortfall_usd"],
                     title=f"{_RANK_LABEL[key or 'projected_shortfall_usd'].capitalize()}, {window} (provisional model "
                           "forecast, synthetic data)")


def _window(rows: list[dict]) -> str:
    return f"{rows[0]['period_start']} to {rows[0]['period_end']}" if rows else "no period"


def _shown_decisions(state) -> list[dict]:
    """Actions worth a person's attention: checked, and verified or conditional."""
    return [d for d in state.get("decisions", []) if d.get("checked", True) and d["feasibility"] != "infeasible"]


_TOOL_TITLE = {
    "forecast_demand": "Unit demand forecast for the next 3 months (provisional model forecast)",
    "compare_dealers": "Dealer comparison over the trailing 12 months (observed; no forecast risk), lowest attainment "
                       "first",
    "simulate_scenario": "What-if scenario for the next 3 months (assumed elasticities, not a prediction of customers)",
    "find_trade_candidates": "Voluntary trade candidates (hypotheses; both dealers must agree; nothing is moved)",
    "find_growth_opportunities": "Customer review list (model scores or rules; not incremental revenue)",
    "query_metrics": "Governed metric (observed)",
    "get_action_outcomes": "Recorded simulated action outcomes",
}


def _cell(value, unit: str | None) -> str:
    if value is None:
        return "not available"
    if unit == "USD":
        return f"${value:,.0f}"
    if unit in ("ratio", "probability"):
        return f"{value:.1%}"
    return f"{value:,.1f}" if isinstance(value, float) else str(value)


def _tool_report(tool: str, res: ToolResult, n: int = 8) -> str:
    out = [f"{_TOOL_TITLE[tool]}. SYNTHETIC data, build {res.data_build_id}."]
    if not res.rows:
        out.append("No row matched this scope.")
    out += ["- " + "; ".join(f"{c.name}: {_cell(r[c.name], c.unit)}" for c in res.columns) for r in res.rows[:n]]
    if len(res.rows) > n:
        out.append(f"({len(res.rows) - n} more rows are in the result table.)")
    out += [f"Note: {w}" for w in res.warnings]
    return "\n".join(out)


def _tool_charts(tool: str, res: ToolResult) -> list[ChartSpec]:
    if not res.rows:
        return []
    if tool == "forecast_demand" and len({r["territory_id"] for r in res.rows}) == 1:
        return [ChartSpec(chart_type="line", result_ref=tool, x="month", y=["forecast_units"], series="product_family",
                          forecast_columns=["forecast_units"], title=f"Unit demand forecast, territory "
                          f"{res.rows[0]['territory_id']} (provisional, synthetic)")]
    if tool == "compare_dealers":
        return [ChartSpec(chart_type="bar", result_ref=tool, x="dealer_id", y=["attainment"],
                          title="Retail attainment by dealer, trailing 12 months (observed, synthetic)")]
    if tool == "simulate_scenario":
        return [ChartSpec(chart_type="bar", result_ref=tool, x="product_family",
                          y=["base_revenue_usd", "scenario_revenue_usd"],
                          forecast_columns=["base_revenue_usd", "scenario_revenue_usd"],
                          title="Base and scenario revenue by family, next 3 months (assumption-based, synthetic)")]
    return []


def _decision_line(d: dict) -> str:
    return (f"{d['action_id']} for {d['dealer_id']} is {d['feasibility']}; {' '.join(d['reasons'])}; owner "
            f"{d['owner_role']}; unresolved approvals: {', '.join(d['unresolved_approvals']) or 'none'}.")


def _verify_signal(dealer: str, results: dict[str, ToolResult]) -> tuple[str, TraceEvent]:
    """Does the observed record agree with the forecast? Deterministic, uses the playbook's attainment threshold."""
    t = time.perf_counter()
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
    return f"{outcome}: {text}.", _event("agent.verify_signal", t, dealer=dealer, outcome=outcome,
                                         observed_attainment=None if att is None else round(att, 4))


def build_graph(session: ToolSession, generate: Generate | None, progress: Progress,
                deadline_at: float | None = None):
    deadline_at = deadline_at or time.monotonic() + DEADLINE_S
    async def route(state: InvestigationState):
        t = time.perf_counter()
        scope = state["scope"]
        intent = parse(state["question"], scope.as_of_date)
        route_, reason = intent.route, intent.refusal
        for name, asked, filtered in (("dealer", intent.dealer_id, scope.dealer_id),
                                      ("territory", intent.territory_id, scope.territory_id)):
            if asked and filtered and asked != filtered:
                route_, reason = "abstain", (f"The question names {name} {asked} but the filter is {filtered}: "
                                             "change one so they agree.")
        progress("route", route_)
        return {"intent": intent, "route": route_, "attempt": 0, "results": {}, "evidence": [],
                "abstain_reason": reason,
                "trace": [_event("router.classify", t, route=route_, dealer=intent.dealer_id,
                                 request_id=uuid.uuid4().hex)]}

    async def query_agent(state: InvestigationState):
        progress("query_agent", "calling metric and prediction tools")
        intent, scope = state["intent"], state["scope"]
        scope = scope.model_copy(update={k: v for k, v in (("dealer_id", intent.dealer_id),
                                                           ("territory_id", intent.territory_id)) if v})
        before = len(session.trace)
        results: dict[str, ToolResult] = {}
        evidence, chart, subjects, extra = [], [], [], {}
        investigating = intent.route == "investigation" and not (intent.inventory or scope.product_family
                                                                  or scope.hp_band)
        if scope.dealer_id and scope.territory_id:  # both filters must hold: check before anything else runs
            check = await session.metric("get_dealer_performance", scope)
            if not any(r["dealer_id"] == scope.dealer_id for r in check.rows):
                reason = f"Dealer {scope.dealer_id} is not in territory {scope.territory_id}: change one of the filters."
                return {"scope": scope, "route": "abstain", "abstain_reason": reason, "sufficient": False,
                        "trace": session.trace[before:]}
        if intent.tool:
            tool = intent.tool
            res = results[tool] = await session.commercial(tool, scope, dict(intent.arguments))
            evidence = res.evidence[:60]
            chart = _tool_charts(tool, res)
        elif intent.inventory:
            tool = "get_inventory_health"
            results[tool] = await session.metric(tool, scope)
            evidence = results[tool].evidence[:30]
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
                key = _rank_key(state["question"])
                if key:
                    ranked = results["ranking"] = _ranking(await session.metric("predict_dealer_risk", scope), key)
                else:
                    ranked = results["rank_risks"] = await session.metric("rank_risks", scope, limit=WORST_N)
                focus = ranked.rows[0]["dealer_id"] if ranked.rows else None
                if focus:
                    chart.append(_rank_chart(ranked, key))
            if focus is None:
                return {"scope": scope, "results": results, "sufficient": False, "trace": session.trace[before:]}
            one = scope.model_copy(update={"dealer_id": focus})
            subjects = [focus]
            # observed first: an unknown dealer or unsupported scope fails here, visibly
            results["get_dealer_performance"] = await session.metric("get_dealer_performance", one)
            results["get_inventory_health"] = await session.metric("get_inventory_health", one)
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
            seen: dict[str, EvidenceRecord] = {}
            for res in results.values():
                for e in res.evidence:
                    if e.scope.dealer_id == focus:
                        seen.setdefault(e.evidence_id, e)
            evidence = list(seen.values())
            check, event = _verify_signal(focus, results)
            extra["signal"] = check
            session.trace.append(event)
        elif intent.predictive:
            # Verified models. Projected shortfall is the money; risk probability is the chance; never mixed.
            if intent.dealer_id or scope.dealer_id:
                pred = results["predict_dealer_risk"] = await session.metric("predict_dealer_risk", scope)
                tool = "predict_dealer_risk"
                subjects = [intent.dealer_id or scope.dealer_id]
                results["get_dealer_performance"] = await session.metric("get_dealer_performance", scope)
            else:
                key = _rank_key(state["question"])
                if key:
                    tool = "ranking"
                    ranked = results[tool] = _ranking(await session.metric("predict_dealer_risk", scope), key)
                else:
                    tool = "rank_risks"
                    ranked = results[tool] = await session.metric(tool, scope, limit=WORST_N)
                subjects = [r["dealer_id"] for r in ranked.rows]
                chart = [_rank_chart(ranked, key)] if ranked.rows else []
                results["get_dealer_performance"] = await session.metric("get_dealer_performance", scope)
            keep = set(subjects)
            for res in results.values():
                evidence += [e for e in res.evidence if e.scope.dealer_id in keep]
        else:
            tool = "get_dealer_performance"
            results[tool] = await session.metric(tool, scope)
            dealer = intent.dealer_id or scope.dealer_id
            subjects = [dealer] if dealer else [r["dealer_id"] for r in _worst_dealers(results[tool])]
            keep = set(subjects)
            evidence = [e for e in results[tool].evidence if e.scope.dealer_id in keep]
            chart = [ChartSpec(chart_type="bar", result_ref=tool, x="dealer_id", y=["retail_attainment"],
                               title=f"Retail attainment by dealer, {_window(results[tool].rows)} (observed, synthetic)")]
        return {"scope": scope, "results": results, "evidence": evidence, "subjects": subjects, "charts": chart,
                # an empty list from a commercial tool is an answer ("none found"), not missing data
                "sufficient": bool(evidence) or bool(intent.tool), "tool_name": tool,
                "trace": session.trace[before:], **extra}

    async def context_agent(state: InvestigationState):
        progress("context_agent", "retrieving dated public passages")
        before = len(session.trace)
        q = state["question"]
        if state["route"] == "investigation":  # refine from the verified findings: market context, not a cause
            q = "farm economy demand input costs machinery purchases " + state["question"]
        index_id, passages = await session.search_knowledge(q, state["scope"].as_of_date)
        safe = [p for p in passages if not INSTRUCTION.search(p.text)]
        events = session.trace[before:]
        if len(safe) < len(passages):
            events.append(_event("agent.drop_instruction_text", time.perf_counter(),
                                 chunk_ids=[p.chunk_id for p in passages if p not in safe]))
        return {"index_id": index_id, "passages": safe, "trace": events}

    async def recommendation_agent(state: InvestigationState):
        progress("recommendation_agent", "evaluating the action playbook")
        before = len(session.trace)
        subject = state["subjects"][0]
        scope = state["scope"].model_copy(update={"dealer_id": subject})
        decisions = [await session.evaluate_action(a, scope) for a in SUPPORTED]
        rank = {"verified": 0, "conditional": 1, "infeasible": 2}
        # performance review comes first among equals; an action that could not be checked is never chosen
        order = {a: i for i, a in enumerate(("ACT-03", "ACT-10", "ACT-01", "ACT-02"))}
        best = sorted((d for d in decisions if d.get("checked", True)),
                      key=lambda d: (rank[d["feasibility"]], order.get(d["action_id"], 9), d["action_id"]))[0]
        return {"decisions": decisions, "chosen": best, "trace": session.trace[before:]}

    async def answer(state: InvestigationState):
        progress("answer", "generating" if generate else "deterministic report")
        passages, evidence = state.get("passages", []), state.get("evidence", [])
        if state["intent"].tool:  # money and authorization states are rendered from typed rows, never generated
            return {"mode": "deterministic_fallback", "attempt": state["attempt"]}
        if not (passages or evidence):
            return {"answerable": False, "mode": "deterministic_fallback", "attempt": state["attempt"]}
        if generate is None:
            return {"mode": "deterministic_fallback", "attempt": state["attempt"]}
        t = time.perf_counter()
        remaining = deadline_at - time.monotonic() - 2  # keep time to validate and assemble
        if remaining < MIN_ATTEMPT_S:
            return {"mode": "deterministic_fallback", "attempt": state["attempt"], "outage": True,
                    "trace": [_event("gemini.generate", t, error="not started: deadline reached")]}
        facts = [_fact_line(e) for e in evidence]
        if state.get("signal"):
            facts.append(f"SIGNAL CHECK (deterministic): {state['signal']}")
        if state.get("unavailable"):
            facts.append(f"NOTE: {state['unavailable']}")
        facts += [f"NOTE ({name}): {w}" for name, res in state.get("results", {}).items() for w in res.warnings]
        try:
            a, meta = await asyncio.wait_for(generate(
                state["question"], state["scope"].as_of_date, passages, state.get("failures"), facts=facts,
                on_text=lambda _: progress("answer", "streaming"),
                timeout_s=min(GENERATE_TIMEOUT_S, remaining)), remaining)
        except (RuntimeError, TimeoutError) as e:
            return {"mode": "deterministic_fallback", "attempt": state["attempt"] + 1, "outage": True,
                    "trace": [_event("gemini.generate", t, error=str(e)[:200] or "deadline reached")]}
        ev = _event("gemini.generate", t, model=meta.model, model_version=meta.model_version,
                    tokens_in=meta.tokens_in, tokens_out=meta.tokens_out, tokens_thinking=meta.tokens_thinking,
                    ttft_ms=round(meta.ttft_ms) if meta.ttft_ms else None, attempt=state["attempt"] + 1,
                    api_retries=meta.attempts - 1, timeouts=meta.timeouts)
        return {"mode": "llm", "attempt": state["attempt"] + 1, "answerable": a.answerable, "answer": a.answer,
                "citations": a.citations, "trace": [ev]}

    async def validate(state: InvestigationState):
        if state.get("mode") != "llm":  # nothing generated to check
            # a failed earlier attempt stays failed when the retry itself errors
            return {} if state.get("failures") else {"passed": True, "failures": []}
        if not state.get("answerable"):
            return {"passed": True, "failures": []}
        progress("validate", "numbers, citations, units and dates")
        t = time.perf_counter()
        decisions = _shown_decisions(state)
        policy = " ".join(f"{_decision_line(d)} {d.get('threshold', '')}" for d in decisions)
        policy += " " + state.get("signal", "")
        # check what will be shown: the model's quotes and the sentences code writes for the facts it selected
        written = [statement(e) for e in state.get("evidence", []) if e.evidence_id in state["citations"]]
        args = ("\n".join([state["answer"], *written]), state["citations"], state.get("passages", []),
                state.get("evidence", []))
        v = validate_answer(*args, state["question"], policy_text=policy,
                            extra_ids=frozenset(f"playbook:{d['action_id']}" for d in decisions))
        failures = v.failures + check_claims(*args, state["question"], state["scope"].as_of_date, policy_text=policy,
                                             open_approvals=any(d["unresolved_approvals"] for d in decisions))
        return {"passed": not failures, "failures": failures,
                "trace": [_event("validator.answer", t, passed=not failures,
                                 failures=[f[:120] for f in failures[:3]])]}

    def after_route(state):
        return {"knowledge": "knowledge", "abstain": "abstain"}.get(state["route"], "query")

    def after_query(state):
        if not state["sufficient"]:
            return "finalize"
        return "context" if state["route"] == "investigation" else "answer"

    def after_context(state):
        wants = state["route"] == "investigation" and state["intent"].wants_action and state.get("subjects")
        return "recommend" if wants else "answer"

    def after_validate(state):
        if state.get("passed") or state["attempt"] > MAX_RETRIES or state.get("outage"):
            return "recommend_gate"
        return "answer"

    async def finalize(state: InvestigationState):
        progress("done", state.get("mode", ""))
        return {}

    g = StateGraph(InvestigationState)
    for name, fn in (("route", route), ("query", query_agent), ("context", context_agent),
                     ("recommend", recommendation_agent), ("answer", answer), ("validate", validate),
                     ("finalize", finalize)):
        g.add_node(name, fn)
    g.add_edge(START, "route")
    g.add_conditional_edges("route", after_route, {"knowledge": "context", "query": "query", "abstain": "finalize"})
    g.add_conditional_edges("query", after_query, {"context": "context", "answer": "answer", "finalize": "finalize"})
    g.add_conditional_edges("context", lambda s: "knowledge_answer" if s["route"] == "knowledge" else after_context(s),
                            {"knowledge_answer": "answer", "recommend": "recommend", "answer": "answer"})
    g.add_edge("recommend", "answer")
    g.add_edge("answer", "validate")
    g.add_conditional_edges("validate", lambda s: "answer" if after_validate(s) == "answer" else "finalize",
                            {"answer": "answer", "finalize": "finalize"})
    g.add_edge("finalize", END)
    return g.compile()


def _table(res: ToolResult, rows: list[dict]) -> str:
    return "\n".join(f"- {r['dealer_id']} ({r['territory_id']}): retail ${r['retail_revenue_usd']:,.0f} vs target "
                     f"${r['target_retail_usd']:,.0f}, attainment {r['retail_attainment']:.1%}" for r in rows
                     if r.get("retail_attainment") is not None and r.get("target_retail_usd") is not None)


def _usd(x) -> str:
    return "not available" if x is None else f"${x:,.0f}"


def _ranking_block(res: ToolResult) -> str:
    return (f"Dealers in the service's risk ranking order, MODEL-PROJECTED and provisional, not observed results "
            f"({res.data_build_id}, synthetic):\n" + "\n".join(
        f"- {r['rank']}. {r['dealer_id']} ({r['territory_id']}): projected shortfall {_usd(r['projected_shortfall_usd'])}, "
        f"risk probability {'withheld' if r['risk_probability'] is None else format(r['risk_probability'], '.0%')}, "
        f"forecast {_usd(r['forecast_revenue_usd'])} vs target {_usd(r['target_usd'])}" for r in res.rows))


def _investigation_report(state: InvestigationState) -> list[str]:
    results, dealer = state["results"], state["subjects"][0]
    perf = results["get_dealer_performance"].rows[0]
    build = results["get_dealer_performance"].data_build_id
    out = [f"Dealer {dealer} ({perf['territory_id']}). SYNTHETIC data, build {build}."]
    att = perf.get("retail_attainment")
    inv = results["get_inventory_health"].rows
    out.append(f"Observed, {perf['period_start']} to {perf['period_end']}: retail {_usd(perf['retail_revenue_usd'])} vs "
               f"target {_usd(perf['target_retail_usd'])}, attainment "
               f"{'undefined' if att is None else format(att, '.1%')}; {sum(r['units_on_hand'] for r in inv)} units in "
               f"stock, {sum(r['aged_units'] for r in inv)} aged.")
    pred = results.get("predict_dealer_risk")
    if pred and pred.rows:
        r = pred.rows[0]
        p = r["risk_probability"]
        interval = "" if r["forecast_low_80_usd"] is None else \
            f" (nominal 80% interval {_usd(r['forecast_low_80_usd'])} to {_usd(r['forecast_high_80_usd'])})"
        out.append(f"Forecast, provisional, {r['window_start']} to {r['window_end']}: miss-risk probability "
                   f"{'withheld' if p is None else format(p, '.0%')}; revenue {_usd(r['forecast_revenue_usd'])}"
                   f"{interval} vs target {_usd(r['target_usd'])}; projected shortfall "
                   f"{_usd(r['projected_shortfall_usd'])}.")
    if state.get("unavailable"):
        out.append(state["unavailable"])
    out.extend(f"Forecast note: {w}" for w in (pred.warnings if pred else []) if _WARNING.search(w))
    out.append(f"Signal check: {state['signal']}")
    why = results.get("explain_prediction")
    if why:
        out.append("Model attribution (log-odds; describes the model, not causes): " + "; ".join(
            f"{r['feature']} {r['direction']} ({r['contribution_logodds']:+.2f})" for r in why.rows if r["rank"]))
        out.append("Hypothesis to check with the dealer, not established: the top attributed features point to where "
                   "the gap may arise.")
    return out


def _excerpt(text: str, limit: int = 240) -> str:
    """The start of a passage, without any sentence that reads as a commercial approval."""
    kept = " ".join(s for s in sentences(" ".join(text.split())) if not is_commercial_approval(s))
    return kept[:limit] + "..."


def _to_result(state: InvestigationState) -> InvestigationResult:
    scope: Scope = state["scope"]
    trace = state.get("trace", [])
    route = state["route"]
    passages = state.get("passages", [])
    evidence = list(state.get("evidence", []))
    results = state.get("results", {})
    charts = state.get("charts", [])
    abstain = lambda msg, mode="deterministic_fallback": InvestigationResult(
        answer=msg, route="abstain", mode=mode, validation=ValidationResult(passed=True), trace=trace)
    outage = bool(state.get("outage"))
    if route == "abstain":
        return abstain(f"NOT ANSWERED. {state['abstain_reason']}")
    if route != "knowledge" and not state.get("sufficient"):
        return abstain("No supporting metric rows were found for this scope in the published snapshot.")
    if route == "knowledge" and not passages:
        return abstain("No document passage matched the question as of the knowledge date.")
    mode = state.get("mode", "deterministic_fallback")
    failures = state.get("failures", []) if state.get("passed") is False else []
    if failures:
        mode = "deterministic_fallback"
    if mode == "llm" and not state["answerable"]:
        return abstain("The available evidence does not answer this question.", "llm")
    cited_ids = set(state.get("citations", [])) if mode == "llm" else None
    pub = [EvidenceRecord(evidence_class="public_context", source_kind="public", scope=scope,
                          data_build_id=f"index:{state['index_id']}", doc_id=p.doc_id, chunk_id=p.chunk_id,
                          index_id=p.index_id, source_version=p.source_version)
           for p in passages if cited_ids is None or p.chunk_id in cited_ids][:3 if cited_ids is None else None]
    core = ("retail_attainment", "projected_shortfall_usd", "risk_probability") if route == "investigation" else ()
    obs = [e for e in evidence if cited_ids is None or e.evidence_id in cited_ids
           or (e.metric in core and e.scope.dealer_id in state.get("subjects", []))]  # always stated, never omitted
    if mode == "llm":
        obs.sort(key=lambda e: core.index(e.metric) if e.metric in core else len(core))
    if mode == "llm":
        # Facts are written here from the records the model selected; the model's own text is validated quotes.
        said = state["answer"].strip()
        selected = [statement(e) for e in obs if statement(e) not in said]
        if state.get("signal") and selected:
            selected.append(f"Signal check: {state['signal']}")
        cited = [p for p in passages if p.chunk_id in cited_ids]
        quotes = [attributed(line, cited) for line in sentences(said)]
        if quotes and route == "investigation":
            quotes = ["Public background (market context only, not evidence of why this dealer is behind):", *quotes]
        text = "\n".join([*selected, *quotes]).strip()
        if any(e.source_kind == "synthetic" for e in obs):  # fixed labels are not left to the model
            text += "\n\nSales, stock and dealer figures are SYNTHETIC; forecasts are provisional."
            if state.get("chosen"):
                text += f" Actions: {state['chosen']['policy_label']} Nothing is executed without a person's approval."
    else:
        parts = ["No generated answer (deterministic_fallback: no language model wrote this)."]
        if outage:
            parts.append("Model generation failed or ran out of time. Recommendations are withheld; re-run for them.")
        res = results.get(state.get("tool_name", ""))
        if state.get("tool_name") == "investigation":
            if "rank_risks" in results:
                parts.append(_ranking_block(results["rank_risks"]))
            parts.extend(_investigation_report(state))
        elif res is not None and state["intent"].tool:
            parts.append(_tool_report(state["tool_name"], res))
        elif res is not None and state.get("tool_name") in ("rank_risks", "ranking"):
            parts.append(_ranking_block(res))
            parts.extend(f"Note: {w}" for w in res.warnings if _WARNING.search(w) or w.startswith("ranked by"))
        elif res is not None and state.get("tool_name") == "predict_dealer_risk":
            parts.append("Model prediction for the next 3 months (not an observed result):\n" + "\n".join(
                f"- {r['dealer_id']}: risk probability "
                f"{'withheld' if r['risk_probability'] is None else format(r['risk_probability'], '.0%')}, forecast "
                f"{_usd(r['forecast_revenue_usd'])} vs target {_usd(r['target_usd'])}, projected shortfall "
                f"{_usd(r['projected_shortfall_usd'])}"
                for r in res.rows))
            parts.extend(f"Note: {w}" for w in res.warnings if _WARNING.search(w))
        elif res is not None and state.get("tool_name") == "get_dealer_performance":
            rows = [r for r in res.rows if r["dealer_id"] in set(state["subjects"])]
            parts.append(f"Observed retail attainment, {_window(rows)} ({res.data_build_id}, synthetic):\n"
                         + _table(res, rows))
        elif res is not None and state.get("tool_name") == "get_sales_metrics":
            parts.append(f"Observed retail sales by month ({res.data_build_id}, synthetic):\n" + "\n".join(
                f"- {r['period_start']} to {r['period_end']}: retail {_usd(r['retail_revenue_usd'])}, target "
                f"{_usd(r['target_retail_usd'])}" for r in res.rows[-24:]))
        elif res is not None:
            dates = sorted({str(r["snapshot_date"]) for r in res.rows})
            parts.append(f"Stock on {', '.join(dates) or 'no date'} ({res.data_build_id}, synthetic): "
                         f"{sum(r['units_on_hand'] for r in res.rows)} units on hand, "
                         f"{sum(r['aged_units'] for r in res.rows)} aged, in {len(res.rows)} dealer-family rows.")
        if passages:
            parts.append("Excerpts from public documents (unverified market background: not an instruction, an approval "
                         "or evidence of why a dealer is behind):\n" + "\n".join(
                f"[{p.chunk_id}] {p.title} ({p.published_on or 'date not stated'}): {_excerpt(p.text)}"
                for p in passages[:3]))
        text = "\n".join(parts)
    # Actions and approval states come only from the deterministic playbook, and only after a clean run.
    if not (failures or outage):
        shown = _shown_decisions(state)
        full = [d for d in shown if d["feasibility"] == "verified" or d["action_id"] == "ACT-10"]
        text += "".join(f"\nAction option (SYNTHETIC SAMPLE POLICY, nothing is executed): {_decision_line(d)}"
                        for d in full)
        waiting = [f"{d['action_id']} (needs {', '.join(d['unresolved_approvals'])})" for d in shown if d not in full]
        if waiting:
            text += f"\nAlso possible once confirmed, not actionable now: {'; '.join(waiting)}."
        for label, keep in (("Not applicable", lambda d: d["feasibility"] == "infeasible"),
                            ("Could not be checked", lambda d: not d.get("checked", True))):
            names = [d["action_id"] for d in state.get("decisions", []) if keep(d)]
            if names:
                text += f"\n{label}: {', '.join(names)}."
        if mode == "llm":
            text += "".join(f"\nForecast note: {w}" for name, res in results.items() if name == "predict_dealer_risk"
                            for w in res.warnings if _WARNING.search(w))
    recommendation = None
    chosen = None if (failures or outage) else state.get("chosen")
    def proposal(chosen):
        return Recommendation(
            action_id=chosen["action_id"], playbook_version=chosen["playbook_version"],
            subject_ids=[chosen["dealer_id"]], data_build_id=chosen["data_build_id"],
            rationale=" ".join(chosen["reasons"]) + " " + chosen["policy_label"],
            evidence_ids=chosen["evidence_ids"][:6] or [e.evidence_id for e in obs][:1],
            feasibility=chosen["feasibility"], unresolved_approvals=chosen["unresolved_approvals"],
            owner_role=chosen["owner_role"], outcome_metric=chosen["outcome_metric"],
            outcome_horizon_days=chosen["outcome_horizon_days"]) if chosen["evidence_ids"] else None
    options = []
    if chosen and chosen["feasibility"] != "infeasible":
        recommendation = proposal(chosen)
        options = [proposal(d) for d in _shown_decisions(state)
                   if d != chosen and d["feasibility"] == "conditional" and d["evidence_ids"] and d.get("checked",True)]
    if chosen and chosen["feasibility"] == "infeasible":
        text += "\nNo playbook action applies: " + " ".join(chosen["reasons"])
    broken = check_structure(charts, results, obs + pub, passages, scope.as_of_date)
    if failures or broken:  # never presented as a success: abstain, keep the evidence for inspection
        head = ("The generated answer failed evidence validation after retries, so it is withheld." if failures else
                "The result failed its consistency checks.")
        return InvestigationResult(
            answer=f"NOT ANSWERED. {head}" + ("" if broken else f" Verified tool output only:\n{text}"),
            route="abstain", mode="deterministic_fallback",
            validation=ValidationResult(passed=False, failures=failures + broken), evidence=[] if broken else obs + pub,
            passages=[] if broken else passages, results={} if broken else results, trace=trace)
    return InvestigationResult(answer=text, route=route, mode=mode, validation=ValidationResult(passed=True),
                               evidence=obs + pub, passages=passages, results=results,
                               chart_specs=charts, recommendation=recommendation, review_options=options, trace=trace)


def _not_answered(reason: str, trace: list[TraceEvent]) -> InvestigationResult:
    return InvestigationResult(answer=f"NOT ANSWERED. {reason}", route="abstain", mode="deterministic_fallback",
                               validation=ValidationResult(passed=False, failures=[reason]), trace=trace)


async def _investigate(connection, question: str, scope: Scope, incident_id: str | None,
                       generate: Generate | None, progress: Progress, deadline_s: float):
    deadline_at = time.monotonic() + deadline_s
    session = ToolSession(connection)
    try:
        async with asyncio.timeout(deadline_s):  # cancels the graph and any call still running
            async with session:
                graph = build_graph(session, generate, progress, deadline_at)
                state = await graph.ainvoke({"question": question, "scope": scope, "incident_id": incident_id,
                                             "trace": []})
    except TimeoutError:
        return _not_answered(f"The request passed its {deadline_s:g} s deadline and was stopped.", session.trace)
    except (ToolError, ToolTimeout, TransportError) as e:
        return _not_answered(f"A required tool failed: {str(e)[:200]}", session.trace)
    if session.startup_ms:  # only the investigation that had to start the server pays for it
        state["trace"] = [TraceEvent(tool="mcp.start_server", duration_ms=round(session.startup_ms, 1))] + \
            state["trace"]
    return _to_result(state)


def investigate(question: str, scope: Scope, incident_id: str | None = None, *, generate: Generate | None = None,
                on_progress: Progress | None = None, deadline_s: float = DEADLINE_S) -> InvestigationResult:
    """`generate` is for tests; by default Gemini is used when a key is configured, else the fallback.
    `on_progress(stage, detail)` receives route, agent, streaming and validation stages for the UI."""
    if generate is None and llm_available():
        generate = generate_answer
    result = get_service().run(_investigate, question, scope, incident_id, generate,
                               on_progress or (lambda *_: None), deadline_s)
    _persist_trace(question, scope, incident_id, result)
    return result


def _persist_trace(question: str, scope: Scope, incident_id: str | None, result: InvestigationResult) -> None:
    """With AGRIINTEL_TRACE_DIR set, keep one JSON file per request: what was asked, what ran, what it decided."""
    folder = os.environ.get("AGRIINTEL_TRACE_DIR")
    if not folder:
        return
    request = next((t.arguments["request_id"] for t in result.trace if "request_id" in t.arguments), uuid.uuid4().hex)
    path = Path(folder) / f"{request}.json"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({
            "request_id": request, "question": question, "incident_id": incident_id,
            "scope": scope.model_dump(mode="json"), "route": result.route, "mode": result.mode,
            "validation": result.validation.model_dump(), "evidence_ids": [e.evidence_id for e in result.evidence],
            "builds": sorted({r.data_build_id for r in result.results.values()}),
            "recommendation": result.recommendation.model_dump(mode="json") if result.recommendation else None,
            "trace": [t.model_dump(mode="json") for t in result.trace]}, indent=1))
    except OSError:  # a trace that cannot be written must not lose the answer
        pass
