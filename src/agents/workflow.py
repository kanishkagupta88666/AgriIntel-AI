"""Copilot entry point (C7): investigate(question, scope, incident_id) -> InvestigationResult.

One LangGraph over a typed shared state (agents/state.py). Three agents, each in its own module:
  query      Query & Analytics: picks MCP tools and returns typed evidence
  context    Context & Research: dated public passages, refined from the findings
  recommend  Commercial Recommendation: judges playbook actions and may ask either of the others for more, once
route -> (context | query | both side by side) -> ... -> answer -> validate (-> answer again) -> finalize.
`mode` is "llm" only when a model's selection passed validation; otherwise the labelled deterministic report is
returned. A refused request calls no tool; a tool failure, deadline or cancellation gives NOT ANSWERED with the
trace kept.
"""
import asyncio
import json
import os
import threading
import time
import uuid
from pathlib import Path
from typing import Awaitable, Callable

from fastmcp.exceptions import ToolError
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, StateGraph

from agents.compose import shown_decisions, to_result as _to_result
from agents.context_agent import context_agent
from agents import model_config as cfg
from agents.context_budget import fit_lines, fit_passages, tokens
from agents.llm import SYSTEM, Answer, LlmMeta, _prompt, generate_answer, llm_available
from agents.models import CONTEXT, QUERY, RECOMMEND, GeminiAdvisor, first_available, input_budget, ready, token_budget
from agents.outbound import WITHHELD, private
from agents.query_agent import query_agent
from agents.recommendation_agent import decision_line, recommendation_agent
from agents.router import company_wide, from_label, parse
from agents.state import InvestigationState
from agents.trace import summarize
from agents.validator import check_claims, statement, validate_answer
from contracts.models import EvidenceRecord, InvestigationResult, Scope, TraceEvent, ValidationResult
from mcp_server.client import ToolSession, ToolTimeout, TransportError, get_service

MAX_RETRIES = 1
DEADLINE_S = 75.0          # below the product adapter's 90 s, which abandons the thread without cancelling it
GENERATE_TIMEOUT_S = 6.0
CLASSIFY_TIMEOUT_S = 2.5
SCREEN_TIMEOUT_S = 3.0
MAX_STEPS = 25             # graph steps; the longest path (two follow-ups, three attempts) is 15
MIN_ATTEMPT_S = 1.0        # do not start a model call with less time than this left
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
            f"{_KIND.get(e.evidence_class, e.evidence_class)}"
            f"{', model ' + e.model_id if e.model_id else ''})")


def _fit(state: InvestigationState, passages, evidence, budget: int) -> tuple[list[str], list, dict]:
    """The facts and passages one request carries. The instructions, the question, the correction and the limitations
    are reserved first; facts and then passages share what is left, each within its own limit."""
    question = state["question"]
    notes = [f"SIGNAL CHECK (deterministic): {state['signal']}"] if state.get("signal") else []
    notes += [f"NOTE: {state['unavailable']}"] if state.get("unavailable") else []
    notes += dict.fromkeys(f"NOTE: {w}" for res in state.get("results", {}).values() for w in res.warnings)
    if builds := sorted({e.data_build_id for e in evidence}):  # said once, not on every line
        notes.insert(0, f"NOTE: every fact is SYNTHETIC data from build {', '.join(builds)}.")
    share = cfg.BUDGETS["notes"] // max(1, len(notes))  # a long limitation is shortened, never dropped
    notes = [n if tokens(n) <= share else n[:share * 2 - 14] + "... (shortened)" for n in notes]
    reserved = tokens(SYSTEM) + tokens(_prompt(question, state["scope"].as_of_date, [], state.get("failures") or [],
                                               notes)) + 60
    # hypotheses (candidate benefits) are shown by the recommendation code, never selected by a model as fact; only
    # synthetic records and their assumptions may be sent
    lines = [_fact_line(e) for e in evidence if e.evidence_class != "hypothesis"
             and e.source_kind in ("synthetic", "assumption")]
    free = max(0, budget - reserved)
    wanted = min(cfg.BUDGETS["passages"], sum(tokens(p.text) + 60 for p in passages))
    # passages carry the answer to a document question, so there they are served first
    facts, dropped = fit_lines(lines, min(cfg.BUDGETS["evidence"], max(0, free - wanted) if state["route"] == "knowledge"
                                          else max(free // 2, free - wanted)), question)
    shown = fit_passages(passages, max(0, min(cfg.BUDGETS["passages"], free - sum(tokens(f) for f in facts))
                                       - 60 * len(passages)))
    if dropped:
        notes.append(f"NOTE: {dropped} lines were left out to fit: do not say the list is complete.")
    prompt = _prompt(question, state["scope"].as_of_date, shown, state.get("failures") or [], facts + notes)
    return facts + notes, shown, {
        "facts": len(facts), "facts_dropped": dropped, "notes": len(notes), "passages": len(shown),
        "passages_cut": sum(a.text != b.text for a, b in zip(passages, shown)) + len(passages) - len(shown),
        "input_estimate": tokens(SYSTEM) + tokens(prompt), "input_budget": budget,
        "output_budget": cfg.BUDGETS["generation"]}


def build_graph(session: ToolSession, generate: Generate | None, progress: Progress,
                deadline_at: float | None = None, advisor=None):
    deadline_at = deadline_at or time.monotonic() + DEADLINE_S

    def remaining() -> float:
        return deadline_at - time.monotonic() - 2  # keep time to validate and assemble

    async def route(state: InvestigationState):
        t = time.perf_counter()
        scope = state["scope"]
        intent = parse(state["question"], scope.as_of_date)
        events, used = [], 0
        if not intent.matched and advisor and remaining() > MIN_ATTEMPT_S and token_budget() > 0:
            started = time.perf_counter()
            try:
                label, meta = await advisor.classify(state["question"], min(CLASSIFY_TIMEOUT_S, remaining()))
            except (RuntimeError, TimeoutError) as e:
                events.append(_event("router.model_classify", started, error=str(e)[:200] or "deadline reached"))
            else:
                intent = from_label(label, state["question"])
                used = (meta.tokens_in or 0) + (meta.tokens_out or 0)
                events.append(_event("router.model_classify", started, agent=QUERY, model=meta.model, label=label,
                                     tokens_in=meta.tokens_in, tokens_out=meta.tokens_out))
        if intent.needs_dealer and intent.actions and not scope.dealer_id:
            intent = company_wide(state["question"]) or intent
        route_, reason = intent.route, intent.refusal
        for name, asked, filtered in (("dealer", intent.dealer_id, scope.dealer_id),
                                      ("territory", intent.territory_id, scope.territory_id)):
            if asked and filtered and asked != filtered:
                route_, reason = "abstain", (f"The question names {name} {asked} but the filter is {filtered}: "
                                             "change one so they agree.")
        if route_ != "abstain" and intent.needs_dealer and not scope.dealer_id:
            route_, reason = "abstain", "Which dealer? Name one (for example D0015) or choose it in the filters."
        progress("route", route_)
        investigation_id = uuid.uuid4().hex
        return {"investigation_id": investigation_id, "intent": intent, "route": route_, "attempt": 0, "results": {},
                "evidence": [], "abstain_reason": reason, "tokens_used": used,
                "trace": [_event("router.classify", t, route=route_, dealer=intent.dealer_id,
                                 request_id=investigation_id), *events]}

    async def query(state: InvestigationState):
        progress("query_agent", "calling metric and prediction tools")
        view = session.fork()
        out = await query_agent(view, state, progress)
        return {**out, "trace": view.trace}

    async def context(state: InvestigationState):
        progress("context_agent", "retrieving dated public passages")
        view = session.fork()
        # When a second search is required by the playbook, screen the combined passages once.
        from agents.context_agent import TOPICS
        from agents.recommendation_agent import signals
        intent = state["intent"]
        defer = (state["route"] == "investigation" and intent.wants_action and not intent.actions
                 and not state.get("decisions") and state.get("subjects") and TOPICS.keys() & signals(state).keys())
        out = await context_agent(view, state, None if defer else advisor, max(MIN_ATTEMPT_S, min(SCREEN_TIMEOUT_S, remaining())))
        return {**out, "trace": view.trace}

    async def recommend(state: InvestigationState):
        progress("recommendation_agent", "evaluating the action playbook")
        view = session.fork()
        out = await recommendation_agent(view, state)
        return {**out, "trace": view.trace}

    async def answer(state: InvestigationState):
        progress("answer", "generating" if generate else "deterministic report")
        passages, evidence = state.get("passages", []), state.get("evidence", [])
        intent = state["intent"]
        table = intent.route == "data" and (intent.series or intent.inventory) and not intent.with_context
        if intent.tool or intent.actions or table:  # money, approvals and tables are written from rows, never generated
            return {"mode": "deterministic_fallback", "attempt": state["attempt"]}
        if state["route"] == "abstain" or (state["route"] != "knowledge" and not state.get("sufficient")):
            return {"mode": "deterministic_fallback", "attempt": state["attempt"]}
        if not (passages or evidence):
            return {"answerable": False, "mode": "deterministic_fallback", "attempt": state["attempt"]}
        if generate is None or state.get("tokens_used", 0) >= token_budget():
            return {"mode": "deterministic_fallback", "attempt": state["attempt"]}
        t = time.perf_counter()
        left = remaining()
        if left < MIN_ATTEMPT_S:
            return {"mode": "deterministic_fallback", "attempt": state["attempt"], "outage": True,
                    "trace": [_event("gemini.generate", t, error="not started: deadline reached")]}
        agent = {"investigation": RECOMMEND, "knowledge": CONTEXT, "data": QUERY}[state["route"]]
        models, reason = ready(agent)
        if not models:  # nothing was asked of a model, so the deterministic answer stands whole
            return {"mode": "deterministic_fallback", "attempt": state["attempt"],
                    "trace": [_event("gemini.generate", t, agent=agent, error=reason)]}
        facts, shown, record = _fit(state, passages, evidence, min(map(input_budget, models)))
        spend = record["input_estimate"] + cfg.BUDGETS["generation"]
        fitted = _event("context.budget", t, agent=agent, **record)
        if state.get("tokens_used", 0) + spend > token_budget():
            return {"mode": "deterministic_fallback", "attempt": state["attempt"], "trace": [fitted, _event(
                "gemini.generate", t, agent=agent, error="not started: the token budget for this investigation is spent")]}
        refused = []
        try:
            a, meta = await asyncio.wait_for(first_available(
                agent, lambda model, seconds: generate(
                    state["question"], state["scope"].as_of_date, shown, state.get("failures"), facts=facts,
                    on_text=lambda _: progress("answer", "streaming"), timeout_s=seconds, model=model),
                min(GENERATE_TIMEOUT_S, left),
                lambda model, started, error: refused.append(
                    _event("gemini.generate", started, agent=agent, model=model, error=error))), min(GENERATE_TIMEOUT_S, left))
        except (RuntimeError, TimeoutError) as e:
            return {"mode": "deterministic_fallback", "attempt": state["attempt"] + 1, "outage": True,
                    "trace": [fitted, *refused,
                              _event("gemini.generate", t, agent=agent, error=str(e)[:200] or "deadline reached")]}
        ev = _event("gemini.generate", t, agent=agent, model=meta.model, model_version=meta.model_version,
                    tokens_in=meta.tokens_in, tokens_out=meta.tokens_out, tokens_thinking=meta.tokens_thinking,
                    ttft_ms=round(meta.ttft_ms) if meta.ttft_ms else None, attempt=state["attempt"] + 1)
        return {"mode": "llm", "attempt": state["attempt"] + 1, "answerable": a.answerable, "answer": a.answer,
                "citations": a.citations, "trace": [fitted, *refused, ev],
                "tokens_used": (meta.tokens_in or 0) + (meta.tokens_out or 0)}

    async def validate(state: InvestigationState):
        if state.get("mode") != "llm":  # nothing generated to check
            # a failed earlier attempt stays failed when the retry itself errors
            return {} if state.get("failures") else {"passed": True, "failures": []}
        if not state.get("answerable"):
            return {"passed": True, "failures": []}
        progress("validate", "numbers, citations, units and dates")
        t = time.perf_counter()
        decisions = shown_decisions(state)
        policy = " ".join(f"{decision_line(d)} {d.get('threshold', '')}" for d in decisions)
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

    AGENT_OF = {"query": QUERY, "context": CONTEXT, "recommend": RECOMMEND}

    def node(name, fn, *, label=None, parallel=False):
        """Records that the node ran, for which agent, and which evidence it read and added."""
        label = label or name

        async def wrapped(state: InvestigationState):
            t = time.perf_counter()
            out = dict(await fn(state) or {})
            agent = AGENT_OF.get(label)
            details = {"node": label, "parallel": parallel}
            if agent:
                read = [e.evidence_id for e in state.get("evidence", [])][:12]
                before = {e.evidence_id for e in state.get("evidence", [])} | {
                    e.evidence_id for e in state.get("policy_evidence", [])}
                added = [e.evidence_id for k in ("evidence", "policy_evidence") for e in out.get(k, [])
                         if e.evidence_id not in before]
                details.update(agent=agent, consumed_evidence_ids=read, produced_evidence_ids=added[:12],
                               passage_ids=[p.chunk_id for p in out.get("passages", [])])
                out["trace"] = [e.model_copy(update={"arguments": {**e.arguments, "agent": agent}})
                                for e in out.get("trace", [])]
            out["trace"] = [*out.get("trace", []), _event("graph.node", t, **details)]
            return out
        return wrapped

    async def finalize(state: InvestigationState):
        progress("done", state.get("mode", ""))
        return {}

    def after_route(state):
        if state["route"] == "abstain":
            return "finalize"
        if state["route"] == "knowledge":
            return "context"
        return ["query_parallel", "context_parallel"] if state["intent"].with_context else "query"

    def after_query(state):
        if state.get("decisions"):  # a follow-up for the recommendation agent: give it back
            return "recommend"
        if not state["sufficient"]:
            return "finalize"
        return "context" if state["route"] == "investigation" else "answer"

    def after_context(state):
        wants = state["route"] == "investigation" and state["intent"].wants_action and state.get("subjects")
        return "recommend" if wants else "answer"

    def after_recommend(state):
        wanted = state.get("requests", {})
        return "query" if wanted.get("analytics") else "context" if wanted.get("context") else "answer"

    def after_validate(state):
        retry = not (state.get("passed") or state["attempt"] > MAX_RETRIES or state.get("outage"))
        return "answer" if retry else "finalize"

    g = StateGraph(InvestigationState)
    for name, fn in (("route", route), ("query", query), ("context", context), ("recommend", recommend),
                     ("answer", answer), ("validate", validate), ("finalize", finalize)):
        g.add_node(name, node(name, fn))
    g.add_node("query_parallel", node("query_parallel", query, label="query", parallel=True))
    g.add_node("context_parallel", node("context_parallel", context, label="context", parallel=True))
    g.add_edge(START, "route")
    g.add_conditional_edges("route", after_route,
                            ["finalize", "context", "query", "query_parallel", "context_parallel"])
    g.add_edge(["query_parallel", "context_parallel"], "answer")  # waits for both
    g.add_conditional_edges("query", after_query, ["recommend", "context", "answer", "finalize"])
    g.add_conditional_edges("context", after_context, ["recommend", "answer"])
    g.add_conditional_edges("recommend", after_recommend, ["query", "context", "answer"])
    g.add_edge("answer", "validate")
    g.add_conditional_edges("validate", after_validate, ["answer", "finalize"])
    g.add_edge("finalize", END)
    return g.compile()


def _not_answered(reason: str, trace: list[TraceEvent]) -> InvestigationResult:
    return InvestigationResult(answer=f"NOT ANSWERED. {reason}", route="abstain", mode="deterministic_fallback",
                               validation=ValidationResult(passed=False, failures=[reason]), trace=trace)


async def _investigate(connection, question: str, scope: Scope, incident_id: str | None,
                       generate: Generate | None, advisor, progress: Progress, deadline_s: float,
                       cancel: threading.Event | None):
    deadline_at = time.monotonic() + deadline_s
    session = ToolSession(connection)
    cancelled = "The request was cancelled by the caller."
    if cancel and cancel.is_set():
        return _not_answered(cancelled, [])
    try:
        async with asyncio.timeout(deadline_s):  # cancels the graph and any call still running
            async with session:
                graph = build_graph(session, generate, progress, deadline_at, advisor)
                work = asyncio.ensure_future(graph.ainvoke(
                    {"question": question, "scope": scope, "incident_id": incident_id, "trace": []},
                    {"recursion_limit": MAX_STEPS}))
                try:
                    while not work.done():
                        if cancel and cancel.is_set():
                            return _not_answered(cancelled, session.trace)
                        await asyncio.wait({work}, timeout=0.1)
                    state = work.result()
                finally:
                    work.cancel()
    except TimeoutError:
        return _not_answered(f"The request passed its {deadline_s:g} s deadline and was stopped.", session.trace)
    except GraphRecursionError:
        return _not_answered("The investigation took too many steps and was stopped.", session.trace)
    except (ToolError, ToolTimeout, TransportError) as e:
        return _not_answered(f"A required tool failed: {str(e)[:200]}", session.trace)
    if session.startup_ms:  # only the investigation that had to start the server pays for it
        state["trace"] = [TraceEvent(tool="mcp.start_server", duration_ms=round(session.startup_ms, 1))] + \
            state["trace"]
    return _to_result(state)


def investigate(question: str, scope: Scope, incident_id: str | None = None, *, generate: Generate | None = None,
                on_progress: Progress | None = None, deadline_s: float = DEADLINE_S, advisor=None,
                cancel: threading.Event | None = None) -> InvestigationResult:
    """`generate` and `advisor` are for tests; by default Gemini is used when a key is configured, else the
    deterministic paths. `on_progress(stage, detail)` receives route, agent, streaming and validation stages.
    Setting `cancel` stops the run and returns a NOT ANSWERED result."""
    if generate is None and llm_available():
        generate = generate_answer
        advisor = advisor or GeminiAdvisor()
    held = private(question)
    if held:  # answered here, without a model, and not kept
        generate = advisor = None
    result = get_service().run(_investigate, question, scope, incident_id, generate, advisor,
                               on_progress or (lambda *_: None), deadline_s, cancel)
    if held:
        result.trace.append(TraceEvent(tool="guard.outbound", duration_ms=0.0, arguments={
            "sent": False, "reason": f"{held} in the question"}))
    _persist_trace(WITHHELD if held else question, scope, incident_id, result)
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
            "summary": summarize(result).model_dump(mode="json"),
            "trace": [t.model_dump(mode="json") for t in result.trace]}, indent=1))
    except OSError:  # a trace that cannot be written must not lose the answer
        pass
