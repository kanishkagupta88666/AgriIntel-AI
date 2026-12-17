"""Context & Research agent: dated public passages for the question, or for what the analytics found.

Retrieval is the published hybrid index. Passages that try to instruct are dropped; a model, when configured, may
drop irrelevant ones and can never add or edit one. Conflicts between sources are not detected automatically.
"""
import time

from agents import model_config as cfg
from agents.context_budget import fit_lines, fit_passages
from agents.entailment import INSTRUCTION
from agents.models import token_budget
from agents.state import InvestigationState
from agents.validator import statement
from contracts.models import TraceEvent
from mcp_server.client import ToolSession

# what the recommendation agent may ask for next, by the action whose situation it found
TOPICS = {"ACT-01": "dealer inventory of used and aged equipment, floorplan and dealer stock",
          "ACT-02": "manufacturer production and dealer order allocation to match retail demand",
          "ACT-04": "sales incentive programs, discounts and dealer promotional support",
          "ACT-05": "farm equipment financing costs, interest rates and credit availability"}
MAX_PASSAGES = 7


async def context_agent(session: ToolSession, state: InvestigationState, advisor, timeout_s: float) -> dict:
    topics = state.get("requests", {}).get("context") or []
    if topics:
        query = "; ".join(TOPICS[t] for t in topics)
    elif state["route"] == "investigation":  # market context for a dealer question, never a cause
        query = "farm economy demand input costs machinery purchases " + state["question"]
    else:
        query = state["question"]
    index_id, found = await session.search_knowledge(query, state["scope"].as_of_date)
    safe = [p for p in found if not INSTRUCTION.search(p.text)]
    if len(safe) < len(found):
        session.trace.append(TraceEvent(tool="agent.drop_instruction_text", duration_ms=0.0,
                                   arguments={"chunk_ids": [p.chunk_id for p in found if p not in safe]}))
    held = state.get("passages", [])
    new = [p for p in safe if p.chunk_id not in {h.chunk_id for h in held}]
    # passages asked for by name are about the dealer's situation, so they come before the general ones
    passages = ([*new[:3], *held, *new[3:]] if topics else new)[:MAX_PASSAGES]
    out = {"index_id": index_id}
    if advisor and passages and state["route"] == "investigation" and \
            state.get("tokens_used", 0) + cfg.BUDGETS["passages"] < token_budget():
        t = time.perf_counter()
        # the hand-off between agents: whole statements, with their units, dates and IDs, within their own limit
        lines, _ = fit_lines([f"[{e.evidence_id}] {statement(e)}" for e in state.get("evidence", [])
                              if e.evidence_class != "hypothesis"], cfg.BUDGETS["handoff"], state["question"])
        findings = "\n".join(lines)
        try:
            keep, meta = await advisor.screen(state["question"], findings,
                                              fit_passages(passages, cfg.BUDGETS["passages"]), timeout_s)
        except (RuntimeError, TimeoutError) as e:  # the screen is optional: keep what retrieval found
            session.trace.append(TraceEvent(tool="agent.screen_relevance", duration_ms=(time.perf_counter() - t) * 1000,
                                       error=str(e)[:200]))
        else:
            kept = [p for p in passages if p.chunk_id in set(keep)]
            session.trace.append(TraceEvent(
                tool="agent.screen_relevance", duration_ms=round((time.perf_counter() - t) * 1000, 1),
                arguments={"model": meta.model, "tokens_in": meta.tokens_in, "tokens_out": meta.tokens_out,
                           "kept": [p.chunk_id for p in kept], "dropped": [p.chunk_id for p in passages if p not in kept]}))
            passages = kept
            out["tokens_used"] = (meta.tokens_in or 0) + (meta.tokens_out or 0)
    if topics:
        out["requests"] = {**state["requests"], "context": []}
    return {**out, "passages": passages}
