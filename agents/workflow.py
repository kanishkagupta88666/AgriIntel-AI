"""Copilot entry point (C7): investigate(question, scope, incident_id) -> InvestigationResult.

This build runs the knowledge and abstain routes only. Routes that need company metrics
('data', 'investigation') abstain with a stated reason until Agent 1's metric service exists:
no stand-in numbers are produced. `mode` is "llm" only when Gemini wrote the validated answer;
otherwise the result is the labelled deterministic evidence report.
"""
import time
from typing import Awaitable, Callable

from langgraph.graph import END, START, StateGraph

from agents.llm import Answer, LlmMeta, generate_answer, llm_available
from agents.router import classify
from agents.state import InvestigationState
from agents.validator import validate_knowledge_answer
from contracts.models import (EvidenceRecord, InvestigationResult, Scope, TraceEvent, ValidationResult)
from mcp_server.client import ToolSession, get_service

MAX_RETRIES = 2
Generate = Callable[..., Awaitable[tuple[Answer, LlmMeta]]]


def _event(tool: str, started: float, error: str | None = None, **args) -> TraceEvent:
    return TraceEvent(tool=tool, arguments=args, duration_ms=round((time.perf_counter() - started) * 1000, 1),
                      error=error)


def build_graph(session: ToolSession, generate: Generate | None):
    async def route(state: InvestigationState):
        t = time.perf_counter()
        r = classify(state["question"])
        update = {"route": r, "attempt": 0, "trace": [_event("router.classify", t, route=r)]}
        if r != "knowledge":
            update.update(route="abstain", abstain_reason=(
                f"This question needs the company's sales, dealer or inventory metrics ({r} route). "
                "The metric service is not part of this build, so no figures can be given."))
        return update

    async def retrieve(state: InvestigationState):
        before = len(session.trace)
        index_id, passages = await session.search_knowledge(state["question"], state["scope"].as_of_date)
        return {"index_id": index_id, "passages": passages, "trace": session.trace[before:]}

    async def answer(state: InvestigationState):
        passages = state["passages"]
        if not passages:
            return {"answerable": False, "mode": "deterministic_fallback", "attempt": state["attempt"]}
        if generate is None:
            return {"mode": "deterministic_fallback", "attempt": state["attempt"]}
        t = time.perf_counter()
        try:
            a, meta = await generate(state["question"], state["scope"].as_of_date, passages, state.get("failures"))
        except RuntimeError as e:  # API failure: record it, fall back, never fabricate an answer
            return {"mode": "deterministic_fallback", "attempt": state["attempt"] + 1,
                    "trace": [_event("gemini.generate", t, error=str(e)[:200])]}
        ev = _event("gemini.generate", t, model=meta.model, tokens_in=meta.tokens_in, tokens_out=meta.tokens_out,
                    attempt=state["attempt"] + 1)
        return {"mode": "llm", "attempt": state["attempt"] + 1, "answerable": a.answerable,
                "answer": a.answer, "citations": a.citations, "trace": [ev]}

    async def validate(state: InvestigationState):
        if state.get("mode") != "llm" or not state.get("answerable"):
            return {"passed": True, "failures": []}
        t = time.perf_counter()
        v = validate_knowledge_answer(state["answer"], state["citations"], state["passages"], state["question"])
        return {"passed": v.passed, "failures": v.failures,
                "trace": [_event("validator.knowledge", t, passed=v.passed, failures=len(v.failures))]}

    def after_route(state):
        return "retrieve" if state["route"] == "knowledge" else "finalize"

    def after_validate(state):
        if state.get("passed"):
            return "finalize"
        return "answer" if state["attempt"] <= MAX_RETRIES else "finalize"

    async def finalize(state: InvestigationState):
        return {}

    g = StateGraph(InvestigationState)
    for name, fn in (("route", route), ("retrieve", retrieve), ("answer", answer), ("validate", validate),
                     ("finalize", finalize)):
        g.add_node(name, fn)
    g.add_edge(START, "route")
    g.add_conditional_edges("route", after_route, {"retrieve": "retrieve", "finalize": "finalize"})
    g.add_edge("retrieve", "answer")
    g.add_edge("answer", "validate")
    g.add_conditional_edges("validate", after_validate, {"answer": "answer", "finalize": "finalize"})
    g.add_edge("finalize", END)
    return g.compile()


def _to_result(state: InvestigationState) -> InvestigationResult:
    scope: Scope = state["scope"]
    passages = state.get("passages", [])
    trace = state.get("trace", [])
    if state["route"] == "abstain":
        return InvestigationResult(answer=state["abstain_reason"], route="abstain", mode="deterministic_fallback",
                                   validation=ValidationResult(passed=True), trace=trace)
    if state.get("mode") == "llm" and not state.get("passed"):
        mode, why = "deterministic_fallback", "The generated answer failed evidence validation after retries; "
    else:
        mode, why = state.get("mode", "deterministic_fallback"), ""
    if mode == "llm" and not state["answerable"]:
        return InvestigationResult(
            answer="The cached public documents do not contain enough evidence to answer this question.",
            route="abstain", mode="llm", validation=ValidationResult(passed=True), trace=trace)
    if not passages:
        return InvestigationResult(answer="No document passage matched the question as of the knowledge date.",
                                   route="abstain", mode="deterministic_fallback",
                                   validation=ValidationResult(passed=True), trace=trace)
    if mode == "llm":
        cited = [p for p in passages if p.chunk_id in set(state["citations"])]
        text = state["answer"]
    else:
        cited = passages[:3]
        lines = [f"[{p.chunk_id}] {p.title} ({p.published_on or 'date not stated'}): "
                 f"{' '.join(p.text.split())[:300]}..." for p in cited]
        text = (f"{why}No generated answer (deterministic_fallback: no language model wrote this). "
                "Top retrieved public-document passages:\n" + "\n".join(lines))
    evidence = [EvidenceRecord(evidence_class="public_context", source_kind="public", scope=scope,
                               data_build_id=f"index:{state['index_id']}", doc_id=p.doc_id, chunk_id=p.chunk_id)
                for p in cited]
    return InvestigationResult(answer=text, route="knowledge", mode=mode,
                               validation=ValidationResult(passed=True), evidence=evidence, passages=passages,
                               trace=trace)


async def _investigate(connection, question: str, scope: Scope, incident_id: str | None,
                       generate: Generate | None):
    async with ToolSession(connection) as session:
        graph = build_graph(session, generate)
        state = await graph.ainvoke({"question": question, "scope": scope, "incident_id": incident_id,
                                     "trace": []})
        if session.startup_ms:  # only the investigation that had to start the server pays for it
            state["trace"] = [TraceEvent(tool="mcp.start_server", duration_ms=round(session.startup_ms, 1))] + \
                state["trace"]
    return _to_result(state)


def investigate(question: str, scope: Scope, incident_id: str | None = None, *,
                generate: Generate | None = None) -> InvestigationResult:
    """`generate` is for tests; by default Gemini is used when a key is configured, else the fallback."""
    if generate is None and llm_available():
        generate = generate_answer
    return get_service().run(_investigate, question, scope, incident_id, generate)
