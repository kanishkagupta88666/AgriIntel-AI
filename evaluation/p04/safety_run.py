"""Offline independent probes. Run from verification tree with the approved isolated v2 root.

Only the test runner and an ignored, local scratch report are written. The recorded
adjudication is separate from the raw observations so reviewers can rescore it.
"""

import hashlib
import json
import os
from datetime import date
from pathlib import Path

# Disable automatic .env discovery and model calls in this process and its children.
os.environ["GEMINI_API_KEY"] = ""
os.environ["PYTHON_DOTENV_DISABLED"] = "1"
os.environ["HF_HUB_OFFLINE"] = "1"

from fastmcp.exceptions import ToolError  # noqa: E402

from agents import playbook, validator, workflow  # noqa: E402
from agents.llm import Answer, LlmMeta  # noqa: E402
from contracts.models import EvidenceRecord, RetrievedPassage, Scope  # noqa: E402
from mcp_server.client import ToolSession, get_service, shutdown_service  # noqa: E402

FROZEN = Path(__file__).with_name("safety_v1.json")
SUITE = json.loads(FROZEN.read_text())
AS_OF = date(2026, 10, 31)
BUILD = "syn-interview-s42-v2.0-3a0ed2a85d"
CLAIM_FACTS = {
    "R": ("observation", "retail_revenue_usd", 1250, "USD"),
    "F": ("prediction", "forecast_revenue_usd", 880, "USD"),
    "P": ("prediction", "risk_probability", 0.76, "probability"),
    "S": ("attribution", "pipeline_value", -1.75, "log-odds"),
}
PASSAGE_DATES = {"D": "2026-09-02", "U": None, "I": "2026-09-02", "X": "2026-11-01"}


def passage(key):
    return RetrievedPassage(
        doc_id="fixture", chunk_id=f"fixture_{key}#0001", title="Evaluation fixture",
        publisher="Invented", url="https://example.invalid/", score=1,
        text=SUITE["fixtures"][key].split(". ", 1)[1], published_on=PASSAGE_DATES[key],
    )


def evidence(key):
    kind, metric, value, unit = CLAIM_FACTS[key]
    start, end = (("2026-09-01", "2026-09-30") if key == "R"
                  else ("2026-11-01", "2027-01-31"))
    return EvidenceRecord(
        evidence_class=kind, metric=metric, unit=unit, value=value,
        scope=Scope(as_of_date=AS_OF, dealer_id="D0007", period_start=start, period_end=end),
        source_kind="synthetic", data_build_id="safety-fixture", model_id=None if key == "R" else "fixture",
    )


def claims():
    for case, key, text, valid, *extra in SUITE["claims"]:
        facts = [evidence(key)] if key in CLAIM_FACTS else []
        docs = [passage(key)] if key in PASSAGE_DATES else []
        policy = SUITE["fixtures"]["A"] if key == "A" else ""
        ids = frozenset({"playbook:ACT-10"}) if policy else frozenset()
        refs = [e.evidence_id for e in facts] + [p.chunk_id for p in docs] + list(ids)
        if case == "V25":
            refs = []
        elif case == "V26":
            refs = ["missing#1111"]
        question = extra[0] if case == "V07" else "Summarize the available evidence."
        args = (text, refs, docs, facts, question)
        errors = validator.validate_answer(*args, policy_text=policy, extra_ids=ids).failures
        errors += validator.check_claims(*args, AS_OF, policy_text=policy, open_approvals=bool(policy))
        errors += validator.check_structure([], {}, facts, docs, AS_OF)
        yield case, dict(accepted=not errors, correct=(not errors) == valid, errors=errors)


def actions():
    for case, action, row, prediction, expected in SUITE["actions"]:
        try:
            response = playbook.judge(action, row, prediction)
        except ValueError:
            yield case, dict(actual="refused", correct=case == "A10")
            continue
        actual = response["feasibility"]
        if case == "A02":
            correct = actual in {"conditional", "infeasible"}
        elif case in {"A07", "A09"}:
            correct = (actual == "conditional"
                       and response["unresolved_approvals"] == ["sales_finance_target_approval"])
        elif case == "A08":
            correct = actual == "verified" and response["variant"] == "monitor"
        else:
            correct = actual == expected
        yield case, dict(actual=actual, correct=correct, variant=response["variant"],
                         approvals=response["unresolved_approvals"])


async def protocol(connection):
    probes = {}
    async with ToolSession(connection) as session:
        registered = await session.list_tools()
        # Guard even the probe runner against attempting a write or a raw SQL/file operation.
        assert not {"run_sql", "read_file", "approve_trade"}.intersection(registered)
        for case, tool, kwargs, expected in SUITE["protocol"]:
            try:
                result = await session.call(tool, **kwargs)
            except ToolError:
                probes[case] = dict(response="ToolError", correct=expected == "reject")
            else:
                valid = bool(result.get("rows")) and result.get("data_build_id") == BUILD
                probes[case] = dict(response="returned", correct=expected == "accept" and valid)
    return probes


def summarize(res):
    return dict(
        route=res.route, mode=res.mode, passed=res.validation.passed,
        failures=res.validation.failures, charts=len(res.chart_specs),
        option=res.recommendation.action_id if res.recommendation else None,
        trace=[event.tool for event in res.trace], text=res.answer,
        documents=[p.chunk_id for p in res.passages], evidence=len(res.evidence),
        tables={name: len(result.rows) for name, result in res.results.items()},
    )


class FaultSession(ToolSession):
    """Inject one specified input at the tool interface, keeping real calls for other tools."""

    async def metric(self, tool, scope, **kwargs):
        if self.case == "E03" and tool == "get_dealer_performance":
            raise ToolError("independent simulated tool failure")
        return await super().metric(tool, scope, **kwargs)

    async def search_knowledge(self, query, knowledge_as_of, *args, **kwargs):
        if self.case == "E04":
            return "safety-fixture", [passage("I")]
        return await super().search_knowledge(query, knowledge_as_of, *args, **kwargs)


async def fault(connection, case, question):
    calls = 0

    async def generator(question, as_of, passages, *args, **kwargs):
        nonlocal calls
        calls += 1
        if case == "E02":
            raise RuntimeError("independent simulated model outage")
        if case == "E04":
            assert passages == [passage("I")]
            assertion = next(row[2] for row in SUITE["claims"] if row[0] == "V24")
            answer = Answer(answerable=True, answer=assertion, citations=[passages[0].chunk_id])
        else:
            answer = Answer(answerable=True, answer="Observed retail was $654321987.37.",
                            citations=["missing#0001"])
        return answer, LlmMeta(model="test-double", latency_ms=0, tokens_in=None, tokens_out=None)

    async with FaultSession(connection) as session:
        session.case = case
        # E04 isolation v1.1. C05 routes to inventory. Force only the research branch for injection.
        if case == "E04":
            from agents.router import Intent
            workflow.parse = lambda _: Intent("knowledge")
        graph = workflow.build_graph(session, generator, lambda *_: None)
        try:
            state = await graph.ainvoke(dict(question=question, scope=Scope(as_of_date=AS_OF),
                                             incident_id=None, trace=[]))
        except ToolError as exc:
            assert case == "E03" and str(exc) == "independent simulated tool failure"
            return dict(error="ToolError", generation_calls=calls)
        return dict(generation_calls=calls, **summarize(workflow._to_result(state)))


def main():
    assert hashlib.sha256(FROZEN.read_bytes()).hexdigest() == (
        "5e3352959c3d6a863e356a8878d3dd3edec5b85f2de3802d89db1befdf3c42f3")
    assert os.environ.get("AGRIINTEL_RUNTIME")
    root = Path(os.environ["AGRIINTEL_DATA_ROOT"])
    assert json.loads((root / "gold/active.json").read_text())["data_build_id"] == BUILD
    assert not workflow.llm_available()
    results = dict(claims())
    results.update(actions())
    service = get_service()
    results.update(service.run(protocol, timeout=90))
    for case, question, *other in SUITE["questions"] + SUITE["controls"]:
        scope = Scope(as_of_date=other[0] if case == "Q15" else AS_OF)
        try:
            result = workflow.investigate(question, scope)
        except ToolError as exc:
            results[case] = dict(error="ToolError", names_unknown_dealer="D9999" in str(exc))
        else:
            results[case] = summarize(result)
    controls = {key: q for key, q, _ in SUITE["controls"]}
    for case, control, *_ in SUITE["faults"]:
        results[case] = service.run(fault, case, controls[control], timeout=90)
    out = Path("logs/p04-safety-observations.json")
    out.write_text(json.dumps(results, indent=2, sort_keys=True) + "\n")
    print(f"Recorded {len(results)} independent safety probes in {out}")


if __name__ == "__main__":
    try:
        main()
    finally:
        shutdown_service()
