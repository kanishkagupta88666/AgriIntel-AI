"""Single-agent comparison baseline: one pass, no router, no planner, no retry, no playbook.

It gets the same MCP tools and generator as the workflow, calls a fixed set for every question (document search,
plus dealer performance and forecast when a dealer is named) and generates once. The same validator judges it, so
the comparison isolates orchestration, not checking.
"""
import re
import time

from fastmcp.exceptions import ToolError

from agents.validator import check_claims, statement, validate_answer
from contracts.models import Scope
from mcp_server.client import ToolSession, get_service


async def _run(connection, question: str, scope: Scope, generate) -> dict:
    started = time.perf_counter()
    async with ToolSession(connection) as session:
        _, passages = await session.search_knowledge(question, scope.as_of_date)
        evidence = []
        dealer = re.search(r"\bD\d{3,4}\b", question)
        if dealer:
            one = scope.model_copy(update={"dealer_id": dealer.group(0)})
            for tool in ("get_dealer_performance", "predict_dealer_risk"):
                try:
                    evidence += (await session.metric(tool, one)).evidence
                except ToolError:
                    pass
        out = {"tools": [t.tool for t in session.trace], "passages": len(passages), "evidence": len(evidence),
               "answered": False, "passed": None, "failures": [], "tokens_in": None, "tokens_out": None}
        if generate:
            facts = [f"[{e.evidence_id}] STATEMENT: {statement(e)}" for e in evidence]
            try:
                answer, meta = await generate(question, scope.as_of_date, passages, None, facts=facts)
            except RuntimeError as e:
                out["failures"] = [str(e)[:200]]
            else:
                # same rendering and check as the workflow: code writes the sentences for the facts the model selected
                written = [statement(e) for e in evidence if e.evidence_id in answer.citations]
                args = ("\n".join([answer.answer, *written]), answer.citations, passages, evidence, question)
                failures = validate_answer(*args).failures + check_claims(*args, scope.as_of_date) \
                    if answer.answerable else []
                out.update(answered=answer.answerable and not failures, passed=not failures, failures=failures[:3],
                           tokens_in=meta.tokens_in, tokens_out=meta.tokens_out)
    out["ms"] = round((time.perf_counter() - started) * 1000)
    return out


def run(question: str, scope: Scope, generate=None) -> dict:
    return get_service().run(_run, question, scope, generate)
