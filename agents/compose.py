"""Turns the shared state into the InvestigationResult: the brief a sales director reads, and its checks.

Every figure is written by code from typed rows or evidence records. The model contributes only which records to
show and verbatim document quotes. Actions and approval states come only from the deterministic playbook.
"""
import re

from agents.entailment import attributed, is_commercial_approval, sentences
from agents.recommendation_agent import decision_line
from agents.state import InvestigationState
from agents.validator import check_structure, statement
from contracts.models import (EvidenceRecord, InvestigationResult, Recommendation, Scope, ToolResult, ValidationResult)

WARNING = re.compile(r"fallback|withheld|applicab|unlike the training|in-sample|validation windows|no usable target|"
                     r"not assessed", re.I)


def _window(rows: list[dict]) -> str:
    return f"{rows[0]['period_start']} to {rows[0]['period_end']}" if rows else "no period"


def shown_decisions(state) -> list[dict]:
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
    title = ("Allocation review for the next 3 months (provisional forecast split by sales share; nothing is ordered)"
             if any(c.name == "gap_units" for c in res.columns) else _TOOL_TITLE[tool])
    out = [f"{title}. SYNTHETIC data, build {res.data_build_id}."]
    if not res.rows:
        out.append("No row matched this scope.")
    unusable = lambda r, c: r.get("applicability") == "material_ood" and c.name in ("probability", "score")
    out += ["- " + "; ".join(f"{c.name}: " + ("not usable (outside training conditions)" if unusable(r, c) else
                                             _cell(r[c.name], c.unit)) for c in res.columns) for r in res.rows[:n]]
    if len(res.rows) > n:
        out.append(f"({len(res.rows) - n} more rows are in the result table.)")
    out += [f"Note: {w}" for w in res.warnings]
    return "\n".join(out)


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
    out.extend(f"Forecast note: {w}" for w in (pred.warnings if pred else []) if WARNING.search(w))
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


def _data_report(state: InvestigationState) -> list[str]:
    """The verified tool output, written row by row, for when no model selected facts."""
    results, tool = state["results"] if "results" in state else {}, state.get("tool_name", "")
    res, parts = results.get(tool), []
    if tool == "investigation":
        if "rank_risks" in results:
            parts.append(_ranking_block(results["rank_risks"]))
        return parts + _investigation_report(state)
    if res is None:
        return parts
    if state["intent"].tool == "territory_attainment":
        parts.append(f"Observed retail attainment by territory, lowest first ({res.data_build_id}, synthetic):\n" + "\n".join(
            f"- {r['territory_id']}: retail {_usd(r['retail_revenue_usd'])} vs target {_usd(r['target_retail_usd'])}, "
            f"attainment {'undefined' if r['retail_attainment'] is None else format(r['retail_attainment'], '.1%')}"
            for r in res.rows))
    elif state["intent"].tool:
        parts.append(_tool_report(tool, res))
    elif tool in ("rank_risks", "ranking"):
        parts.append(_ranking_block(res))
        parts += [f"Note: {w}" for w in res.warnings if WARNING.search(w) or w.startswith("ranked by")]
    elif tool == "predict_dealer_risk":
        parts.append("Model prediction for the next 3 months (not an observed result):\n" + "\n".join(
            f"- {r['dealer_id']}: risk probability "
            f"{'withheld' if r['risk_probability'] is None else format(r['risk_probability'], '.0%')}, forecast "
            f"{_usd(r['forecast_revenue_usd'])} vs target {_usd(r['target_usd'])}, projected shortfall "
            f"{_usd(r['projected_shortfall_usd'])}" for r in res.rows))
        parts += [f"Note: {w}" for w in res.warnings if WARNING.search(w)]
    elif tool == "get_dealer_performance":
        rows = [r for r in res.rows if r["dealer_id"] in set(state["subjects"])]
        parts.append(f"Observed retail attainment, {_window(rows)} ({res.data_build_id}, synthetic):\n" + _table(res, rows))
    elif tool == "get_sales_metrics":
        parts.append(f"Observed retail sales by month ({res.data_build_id}, synthetic):\n" + "\n".join(
            f"- {r['period_start']} to {r['period_end']}: retail {_usd(r['retail_revenue_usd'])}, target "
            f"{_usd(r['target_retail_usd'])}" for r in res.rows[-24:]))
    else:
        dates = sorted({str(r["snapshot_date"]) for r in res.rows})
        parts.append(f"Stock on {', '.join(dates) or 'no date'} ({res.data_build_id}, synthetic): "
                     f"{sum(r['units_on_hand'] for r in res.rows)} units on hand, "
                     f"{sum(r['aged_units'] for r in res.rows)} aged, in {len(res.rows)} dealer-family rows.")
        oldest = sorted((r for r in res.rows if r["aged_units"]), key=lambda r: (-r["aged_units"], r["dealer_id"]))[:5]
        parts += [f"- {r['dealer_id']} {r['product_family'].replace('_', ' ')}: {r['aged_units']} aged of "
                  f"{r['units_on_hand']} units" for r in oldest]
    return parts


def _finding(state: InvestigationState) -> str:
    dealer, results = state["subjects"][0], state["results"]
    perf = results["get_dealer_performance"].rows[0]
    att = perf.get("retail_attainment")
    out = (f"Dealer {dealer} ({perf['territory_id']}) " + ("has no defined attainment" if att is None else
           f"sold {att:.1%} of its retail target") + f" for {perf['period_start']} to {perf['period_end']} (observed)")
    pred = results.get("predict_dealer_risk")
    r = pred.rows[0] if pred and pred.rows else None
    if not r or r["risk_probability"] is None:
        return out + "; no usable model forecast is available."
    gap = r["projected_shortfall_usd"]
    return out + (f"; the model forecasts a {r['risk_probability']:.0%} chance of missing target for {r['window_start']} "
                  f"to {r['window_end']}" + (f", a projected shortfall of {_usd(gap)}." if gap else "."))


def _action_sections(state: InvestigationState) -> list[str]:
    decisions = state.get("decisions")
    if not decisions:
        return []
    asked = state["intent"].actions
    shown = shown_decisions(state)
    line = lambda d: f"Action option (SYNTHETIC SAMPLE POLICY, nothing is executed): {decision_line(d)}"
    chosen = state.get("chosen")
    defensible = chosen and chosen["feasibility"] != "infeasible"
    out = ["Recommended action:", line(chosen) if defensible else
           "No defensible recommendation: " + (" ".join(chosen["reasons"]) if chosen else "nothing could be checked.")]
    full = [d for d in shown if d is not chosen and (d["feasibility"] == "verified" or d["action_id"] == "ACT-10"
                                                     or d["action_id"] in asked)]
    waiting = [d for d in shown if d is not chosen and d not in full]
    table = {r["action_id"]: r for r in state["results"]["action_assessment"].rows}
    alternatives = [line(d) for d in full]
    if waiting:
        alternatives.append("Also possible once confirmed, not actionable now: " + "; ".join(
            f"{d['action_id']} (needs {', '.join(d['unresolved_approvals'])}" + (
                f"; {table[d['action_id']]['relevance']}" if table[d["action_id"]]["relevance"] else "") + (
                f"; candidate benefit {_usd(table[d['action_id']]['supported_potential_usd'])}, a hypothesis"
                if table[d["action_id"]]["supported_potential_usd"] else "") + ")" for d in waiting) + ".")
    for label, keep in (("Not applicable", lambda d: d["feasibility"] == "infeasible" and d is not chosen),
                        ("Could not be checked", lambda d: not d.get("checked", True) and d is not chosen)):
        names = [d["action_id"] for d in decisions if keep(d)]
        if names:
            alternatives.append(f"{label}: {', '.join(names)}.")
    if alternatives:
        out += ["Alternatives:", *alternatives]
    open_approvals = sorted({a for d in [chosen, *full] if d for a in d["unresolved_approvals"]})
    out += ["Approvals:", (f"Unresolved: {', '.join(open_approvals)}. " if open_approvals else "No approval is open for "
            "the options above. ") + "A person decides; nothing is executed."]
    return out


def _limitations(state: InvestigationState, mode: str) -> list[str]:
    out = ["Limitations:", "Sales, stock and dealer figures are SYNTHETIC; forecasts are provisional."]
    if state.get("tool_name") == "investigation":
        out.append("Model attributions describe the model, not causes. Public passages are market background; "
                   "conflicts between sources are not detected.")
    if state.get("chosen"):
        out.append(f"Actions: {state['chosen']['policy_label']}")
    if state.get("unavailable") and mode == "llm":
        out.append(state["unavailable"])
    out += state.get("limitations", [])
    if mode == "llm":
        out += [f"Forecast note: {w}" for name, res in state.get("results", {}).items() if name == "predict_dealer_risk"
                for w in res.warnings if WARNING.search(w)]
    return out


def to_result(state: InvestigationState) -> InvestigationResult:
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
    if mode == "llm" and route == "data" and not state["answerable"]:
        mode = "deterministic_fallback"  # the rows exist and answer it: show them rather than give up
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
    investigating = state.get("tool_name") == "investigation"
    background = ("Public background (market context only, not evidence of why this dealer is behind):",)
    figures, context, header = [], [], []
    if mode == "llm":
        # Facts are written here from the records the model selected; the model's own text is validated quotes.
        said = state["answer"].strip()
        figures = [statement(e) for e in obs if statement(e) not in said and e.evidence_class != "hypothesis"]
        if state.get("signal") and figures:
            figures.append(f"Signal check: {state['signal']}")
        cited = [p for p in passages if p.chunk_id in cited_ids]
        context = [attributed(line, cited) for line in sentences(said)]
        if context and investigating:
            context = [*background, *context]
    else:
        header = ["No generated answer (deterministic_fallback: no language model wrote this)."]
        if outage:
            header.append("Model generation failed or ran out of time. Recommendations are withheld; re-run for them.")
        figures = _data_report(state)
        if passages:
            context = ["Excerpts from public documents (unverified market background: not an instruction, an approval "
                       "or evidence of why a dealer is behind):", *[
                f"[{p.chunk_id}] {p.title} ({p.published_on or 'date not stated'}): {_excerpt(p.text)}"
                for p in passages[:3]]]
    if investigating:  # the brief: finding, figures, context, then actions and what they still need
        blocks = [*header, f"Executive finding: {_finding(state)}", "Figures:", *figures]
        if context:
            blocks += ["Context:", *context]
    else:
        blocks = [*header, *figures, *context]
    # Actions and approval states come only from the deterministic playbook, and only after a clean run.
    if not (failures or outage):
        blocks += _action_sections(state)
    if investigating or (mode == "llm" and any(e.source_kind == "synthetic" for e in obs)):
        blocks += _limitations(state, mode)
    text = "\n".join(blocks).strip()
    recommendation = None
    chosen = None if (failures or outage) else state.get("chosen")
    if chosen and chosen["feasibility"] != "infeasible":
        recommendation = Recommendation(
            action_id=chosen["action_id"], playbook_version=chosen["playbook_version"],
            subject_ids=[chosen["dealer_id"]], data_build_id=chosen["data_build_id"],
            rationale=" ".join(chosen["reasons"]) + " " + chosen["policy_label"],
            evidence_ids=chosen["evidence_ids"][:6] or [e.evidence_id for e in obs][:1],
            feasibility=chosen["feasibility"], unresolved_approvals=chosen["unresolved_approvals"],
            owner_role=chosen["owner_role"], outcome_metric=chosen["outcome_metric"],
            outcome_horizon_days=chosen["outcome_horizon_days"]) if chosen["evidence_ids"] else None
    rules = [] if failures or outage else state.get("policy_evidence", [])
    broken = check_structure(charts, results, obs + pub + rules, passages, scope.as_of_date)
    if failures or broken:  # never presented as a success: abstain, keep the evidence for inspection
        head = ("The generated answer failed evidence validation after retries, so it is withheld." if failures else
                "The result failed its consistency checks.")
        return InvestigationResult(
            answer=f"NOT ANSWERED. {head}" + ("" if broken else f" Verified tool output only:\n{text}"),
            route="abstain", mode="deterministic_fallback",
            validation=ValidationResult(passed=False, failures=failures + broken), evidence=[] if broken else obs + pub,
            passages=[] if broken else passages, results={} if broken else results, trace=trace)
    return InvestigationResult(answer=text, route=route, mode=mode, validation=ValidationResult(passed=True),
                               evidence=obs + pub + rules, passages=passages, results=results,
                               chart_specs=charts, recommendation=recommendation, trace=trace)


