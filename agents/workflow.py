"""Copilot entry point (C7): investigate(question, scope, incident_id) -> InvestigationResult.

Three runtime agents inside one LangGraph (README section 12):
  Query & Analytics        resolves the dealer or territory, calls the metric tools, picks a chart
  Context & Research       retrieves dated public passages (refined from the verified findings when investigating)
  Commercial Recommendation evaluates playbook actions ACT-03 and ACT-10 through evaluate_action
Routes: knowledge, data, investigation, abstain. Numbers and citations are checked by a deterministic validator,
with at most MAX_RETRIES regenerations. `mode` is "llm" only when Gemini wrote an answer that passed validation;
otherwise the labelled deterministic evidence report is returned. Nothing here fabricates a number.
"""
import time
from typing import Awaitable, Callable

from langgraph.graph import END, START, StateGraph

from agents.llm import Answer, LlmMeta, generate_answer, llm_available
from agents.router import parse
from agents.state import InvestigationState
from agents.validator import validate_answer
from contracts.models import (ChartSpec, EvidenceRecord, InvestigationResult, Recommendation, Scope, ToolResult,
                              TraceEvent, ValidationResult)
from mcp_server.client import ToolSession, get_service

MAX_RETRIES = 2
WORST_N = 5
Generate = Callable[..., Awaitable[tuple[Answer, LlmMeta]]]
Progress = Callable[[str, str], None]


def _event(tool: str, started: float, error: str | None = None, **args) -> TraceEvent:
    return TraceEvent(tool=tool, arguments=args, duration_ms=round((time.perf_counter() - started) * 1000, 1),
                      error=error)


_KIND = {"observation": "observed result", "prediction": "MODEL PREDICTION, not an observed result",
         "attribution": "model explanation (contribution to the model's log-odds), not a real-world cause"}


def _fact_line(e: EvidenceRecord) -> str:
    s = e.scope
    return (f"[{e.evidence_id}] {e.metric}={e.value} {e.unit or ''} dealer={s.dealer_id} "
            f"window={s.period_start}..{s.period_end} ({_KIND.get(e.evidence_class, e.evidence_class)}; "
            f"synthetic data, build {e.data_build_id}{', model ' + e.model_id if e.model_id else ''})")


def _worst_dealers(result: ToolResult, n: int = WORST_N) -> list[dict]:
    """Lowest observed attainment first. Dealers with undefined attainment are listed separately, never ranked."""
    ranked = sorted((r for r in result.rows if r["retail_attainment"] is not None),
                    key=lambda r: r["retail_attainment"])
    return ranked[:n]


def build_graph(session: ToolSession, generate: Generate | None, progress: Progress):
    async def route(state: InvestigationState):
        t = time.perf_counter()
        intent = parse(state["question"])
        progress("route", intent.route)
        return {"intent": intent, "route": intent.route, "attempt": 0, "results": {}, "evidence": [],
                "trace": [_event("router.classify", t, route=intent.route, dealer=intent.dealer_id)]}

    async def query_agent(state: InvestigationState):
        progress("query_agent", "calling metric and prediction tools")
        intent, scope = state["intent"], state["scope"]
        scope = scope.model_copy(update={k: v for k, v in (("dealer_id", intent.dealer_id),
                                                           ("territory_id", intent.territory_id)) if v})
        before = len(session.trace)
        results: dict[str, ToolResult] = {}
        evidence, chart, subjects = [], [], []
        if intent.inventory:
            results["get_inventory_health"] = await session.metric("get_inventory_health", scope)
            evidence = results["get_inventory_health"].evidence[:30]
            tool = "get_inventory_health"
        elif intent.predictive:
            # Verified models: ranking is by projected shortfall in USD, risk probability beside it (C4).
            if intent.dealer_id:
                pred = results["predict_dealer_risk"] = await session.metric("predict_dealer_risk", scope)
                tool = "predict_dealer_risk"
                subjects = [intent.dealer_id]
                if intent.wants_action and pred.rows:
                    results["explain_prediction"] = await session.explain(pred.rows[0]["prediction_id"], top=5)
                results["get_dealer_performance"] = await session.metric("get_dealer_performance", scope)
            else:
                ranked = results["rank_risks"] = await session.metric("rank_risks", scope, limit=WORST_N)
                tool = "rank_risks"
                subjects = [r["dealer_id"] for r in ranked.rows]
                chart = [ChartSpec(chart_type="bar", title="Projected 3-month shortfall in USD (model forecast)",
                                   result_ref="rank_risks", x="dealer_id", y=["projected_shortfall_usd"])]
                results["get_dealer_performance"] = await session.metric("get_dealer_performance", scope)
            keep = set(subjects)
            for name, res in results.items():
                evidence += [e for e in res.evidence if e.scope.dealer_id in keep]
        else:
            results["get_dealer_performance"] = await session.metric("get_dealer_performance", scope)
            tool = "get_dealer_performance"
            subjects = [r["dealer_id"] for r in _worst_dealers(results[tool])] if not intent.dealer_id \
                else [intent.dealer_id]
            keep = set(subjects)
            evidence = [e for e in results[tool].evidence if e.scope.dealer_id in keep]
            chart = [ChartSpec(chart_type="bar", title="Retail attainment by dealer, last 3 complete months",
                               result_ref=tool, x="dealer_id", y=["retail_attainment"])]
        return {"scope": scope, "results": results, "evidence": evidence, "subjects": subjects, "charts": chart,
                "sufficient": bool(evidence), "tool_name": tool, "trace": session.trace[before:]}

    async def context_agent(state: InvestigationState):
        progress("context_agent", "retrieving dated public passages")
        before = len(session.trace)
        q = state["question"]
        if state["route"] == "investigation":  # refine from the verified findings: market context, not a cause
            q = "farm economy demand input costs machinery purchases " + state["question"]
        index_id, passages = await session.search_knowledge(q, state["scope"].as_of_date)
        return {"index_id": index_id, "passages": passages, "trace": session.trace[before:]}

    async def recommendation_agent(state: InvestigationState):
        progress("recommendation_agent", "evaluating ACT-03 and ACT-10")
        before = len(session.trace)
        subject = state["subjects"][0]
        scope = state["scope"].model_copy(update={"dealer_id": subject})
        decisions = [await session.evaluate_action(a, scope) for a in ("ACT-03", "ACT-10")]
        rank = {"verified": 0, "conditional": 1, "infeasible": 2}
        best = sorted(decisions, key=lambda d: (rank[d["feasibility"]], d["action_id"]))[0]
        return {"decisions": decisions, "chosen": best, "trace": session.trace[before:]}

    async def answer(state: InvestigationState):
        progress("answer", "generating" if generate else "deterministic report")
        passages, evidence = state.get("passages", []), state.get("evidence", [])
        if not (passages or evidence):
            return {"answerable": False, "mode": "deterministic_fallback", "attempt": state["attempt"]}
        if generate is None:
            return {"mode": "deterministic_fallback", "attempt": state["attempt"]}
        t = time.perf_counter()
        facts = [_fact_line(e) for e in evidence]
        chosen = state.get("chosen")
        if chosen:
            facts.append(f"[playbook:{chosen['action_id']}] PLAYBOOK DECISION (deterministic, SYNTHETIC SAMPLE POLICY): {chosen['action_id']} "
                         f"{chosen['name'] if 'name' in chosen else ''} for {chosen['dealer_id']} is "
                         f"{chosen['feasibility']}; {' '.join(chosen['reasons'])}; owner {chosen['owner_role']}; "
                         f"unresolved approvals: {chosen['unresolved_approvals'] or 'none'}. Mention this decision; "
                         "do not invent other actions.")
        facts += [f"NOTE ({name}): {w}" for name, res in state.get("results", {}).items() for w in res.warnings]
        try:
            a, meta = await generate(state["question"], state["scope"].as_of_date, passages, state.get("failures"),
                                     facts=facts, on_text=lambda _: progress("answer", "streaming"))
        except RuntimeError as e:
            return {"mode": "deterministic_fallback", "attempt": state["attempt"] + 1,
                    "trace": [_event("gemini.generate", t, error=str(e)[:200])]}
        ev = _event("gemini.generate", t, model=meta.model, tokens_in=meta.tokens_in, tokens_out=meta.tokens_out,
                    ttft_ms=round(meta.ttft_ms) if meta.ttft_ms else None, attempt=state["attempt"] + 1)
        return {"mode": "llm", "attempt": state["attempt"] + 1, "answerable": a.answerable, "answer": a.answer,
                "citations": a.citations, "trace": [ev]}

    async def validate(state: InvestigationState):
        if state.get("mode") != "llm" or not state.get("answerable"):
            return {"passed": True, "failures": []}
        progress("validate", "numbers and citations")
        t = time.perf_counter()
        chosen = state.get("chosen") or {}
        v = validate_answer(state["answer"], state["citations"], state.get("passages", []),
                            state.get("evidence", []), state["question"],
                            policy_text=" ".join(chosen.get("reasons", [])) + f" {chosen.get('threshold', '')}",
                            extra_ids=frozenset({f"playbook:{chosen['action_id']}"}) if chosen else frozenset())
        return {"passed": v.passed, "failures": v.failures,
                "trace": [_event("validator.answer", t, passed=v.passed, failures=[f[:120] for f in v.failures[:3]])]}

    def after_route(state):
        return "knowledge" if state["route"] == "knowledge" else "query"

    def after_query(state):
        if not state["sufficient"]:
            return "finalize"
        return "context" if state["route"] == "investigation" else "answer"

    def after_context(state):
        wants = state["route"] == "investigation" and state["intent"].wants_action and state.get("subjects")
        return "recommend" if wants else "answer"

    def after_validate(state):
        if state.get("passed") or state["attempt"] > MAX_RETRIES:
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
    g.add_conditional_edges("route", after_route, {"knowledge": "context", "query": "query"})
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


def _to_result(state: InvestigationState) -> InvestigationResult:
    scope: Scope = state["scope"]
    trace = state.get("trace", [])
    route = state["route"]
    passages = state.get("passages", [])
    evidence = list(state.get("evidence", []))
    results = state.get("results", {})
    abstain = lambda msg, mode="deterministic_fallback": InvestigationResult(
        answer=msg, route="abstain", mode=mode, validation=ValidationResult(passed=True), trace=trace)
    if route != "knowledge" and not state.get("sufficient"):
        return abstain("No supporting metric rows were found for this scope in the published snapshot.")
    if route == "knowledge" and not passages:
        return abstain("No document passage matched the question as of the knowledge date.")
    mode = state.get("mode", "deterministic_fallback")
    why = ""
    if mode == "llm" and not state.get("passed"):
        mode, why = "deterministic_fallback", "The generated answer failed evidence validation after retries; "
    if mode == "llm" and not state["answerable"]:
        return abstain("The available evidence does not answer this question.", "llm")
    cited_ids = set(state.get("citations", [])) if mode == "llm" else None
    pub = [EvidenceRecord(evidence_class="public_context", source_kind="public", scope=scope,
                          data_build_id=f"index:{state['index_id']}", doc_id=p.doc_id, chunk_id=p.chunk_id)
           for p in passages if cited_ids is None or p.chunk_id in cited_ids][:3 if cited_ids is None else None]
    obs = [e for e in evidence if cited_ids is None or e.evidence_id in cited_ids]
    if mode == "llm":
        text = state["answer"]
    else:
        parts = [f"{why}No generated answer (deterministic_fallback: no language model wrote this)."]
        res = results.get(state.get("tool_name", ""))
        if res is not None and state.get("tool_name") == "rank_risks":
            parts.append(f"Dealers ranked by MODEL-PROJECTED 3-month shortfall (not observed results; {res.data_build_id}, "
                         "synthetic; risk_probability shown beside it, not multiplied in):\n" + "\n".join(
                f"- {r['rank']}. {r['dealer_id']} ({r['territory_id']}): projected shortfall ${r['projected_shortfall_usd']:,.0f}, "
                f"risk probability {r['risk_probability']:.0%}, forecast ${r['forecast_revenue_usd']:,.0f} vs target "
                f"${r['target_usd']:,.0f}" for r in res.rows))
            parts.extend(f"Note: {w}" for w in res.warnings[:2])
        elif res is not None and state.get("tool_name") == "predict_dealer_risk":
            parts.append("Model prediction for the next 3 months (not an observed result):\n" + "\n".join(
                f"- {r['dealer_id']}: risk probability {r['risk_probability']:.0%}, forecast ${r['forecast_revenue_usd']:,.0f} "
                f"vs target ${r['target_usd'] or 0:,.0f}, projected shortfall ${r['projected_shortfall_usd'] or 0:,.0f}"
                for r in res.rows))
            parts.extend(f"Note: {w}" for w in res.warnings[:2])
        elif res is not None and state.get("tool_name") == "get_dealer_performance":
            rows = [r for r in res.rows if r["dealer_id"] in set(state["subjects"])]
            parts.append(f"Observed retail attainment, last 3 complete months ({res.data_build_id}, synthetic):\n"
                         + _table(res, rows))
        elif res is not None:
            parts.append(f"{len(res.rows)} inventory rows returned from {res.data_build_id} (synthetic).")
        if passages:
            parts.append("Public-document context:\n" + "\n".join(
                f"[{p.chunk_id}] {p.title} ({p.published_on or 'date not stated'}): {' '.join(p.text.split())[:240]}..."
                for p in passages[:3 if route != "knowledge" else 3]))
        text = "\n".join(parts)
    recommendation = None
    chosen = state.get("chosen")
    if chosen and chosen["feasibility"] != "infeasible":
        recommendation = Recommendation(
            action_id=chosen["action_id"], playbook_version=chosen["playbook_version"],
            subject_ids=[chosen["dealer_id"]], data_build_id=chosen["data_build_id"],
            rationale=" ".join(chosen["reasons"]) + " " + chosen["policy_label"],
            evidence_ids=chosen["evidence_ids"][:6] or [e.evidence_id for e in obs][:1],
            feasibility=chosen["feasibility"], unresolved_approvals=chosen["unresolved_approvals"],
            owner_role=chosen["owner_role"], outcome_metric=chosen["outcome_metric"],
            outcome_horizon_days=chosen["outcome_horizon_days"]) if chosen["evidence_ids"] else None
    if chosen and chosen["feasibility"] == "infeasible":
        text += "\nNo playbook action applies: " + " ".join(chosen["reasons"])
    return InvestigationResult(answer=text, route=route, mode=mode, validation=ValidationResult(passed=True),
                               evidence=obs + pub, passages=passages, results=results,
                               chart_specs=state.get("charts", []), recommendation=recommendation, trace=trace)


async def _investigate(connection, question: str, scope: Scope, incident_id: str | None,
                       generate: Generate | None, progress: Progress):
    async with ToolSession(connection) as session:
        graph = build_graph(session, generate, progress)
        state = await graph.ainvoke({"question": question, "scope": scope, "incident_id": incident_id,
                                     "trace": []})
        if session.startup_ms:  # only the investigation that had to start the server pays for it
            state["trace"] = [TraceEvent(tool="mcp.start_server", duration_ms=round(session.startup_ms, 1))] + \
                state["trace"]
    return _to_result(state)


def investigate(question: str, scope: Scope, incident_id: str | None = None, *, generate: Generate | None = None,
                on_progress: Progress | None = None) -> InvestigationResult:
    """`generate` is for tests; by default Gemini is used when a key is configured, else the fallback.
    `on_progress(stage, detail)` receives route, agent, streaming and validation stages for the UI."""
    if generate is None and llm_available():
        generate = generate_answer
    return get_service().run(_investigate, question, scope, incident_id, generate, on_progress or (lambda *_: None))
