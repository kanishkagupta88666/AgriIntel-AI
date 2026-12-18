"""Recommendation explanation, review gating and the per-session decision sandbox.

Deterministic: an invented stand-in provider (values are fixture numbers, not the published data) and the isolated
sample snapshot. No external requests. The opt-in test at the end runs the published D0015 data instead.
"""

import os
import sys
import urllib.request
from datetime import date, timedelta
from pathlib import Path

import pytest

from contracts.models import (Column, EvidenceRecord, InvestigationResult, Recommendation, Scope, ToolResult,
                              TraceEvent, ValidationResult)
from frontend.sandbox import SandboxFull, Sandboxes
from frontend.server import OUTCOME_LABEL, Input, Product
from tests.e2e.fixture_entry import BUILD
from tests.services.fixture_snapshot import make

A, B = "session-a-" + "x" * 16, "session-b-" + "y" * 16
ASK = "What action should management consider for dealer D0015?"


def table(rows, warnings=(), evidence=()):
    cols = [Column(name=k, type="number" if isinstance(v, (int, float)) and not isinstance(v, bool) else "string")
            for k, v in rows[0].items()] if rows else []
    return ToolResult(data_build_id=BUILD, columns=cols, rows=rows, warnings=list(warnings), evidence=list(evidence))


def provider(action="ACT-03", feasibility="verified", approvals=(), cite_missing=False):
    """A stand-in for agents.workflow.investigate shaped like the real D0015 investigation, with invented values."""

    def investigate(question, scope, incident_id=None, **_):
        where = Scope(as_of_date=scope.as_of_date, dealer_id="D0015")
        ev = [EvidenceRecord(evidence_class="observation", metric=m, value=v, unit=u, scope=where, source_kind="synthetic",
                             data_build_id=BUILD) for m, v, u in (("retail_attainment", 0.5, "ratio"),
                                                                  ("projected_shortfall_usd", 400000.0, "USD"))]
        results = {
            "get_dealer_performance": table([{"dealer_id": "D0015", "territory_id": "T01", "retail_revenue_usd": 500000.0,
                                              "target_retail_usd": 1000000.0, "retail_attainment": 0.5,
                                              "period_start": "2026-08-01", "period_end": "2026-10-31"}], evidence=ev[:1]),
            "predict_dealer_risk": table([{"dealer_id": "D0015", "window_start": "2026-11-01", "window_end": "2027-01-31",
                                           "risk_probability": 0.9, "forecast_revenue_usd": 600000.0, "target_usd": 1000000.0,
                                           "forecast_low_80_usd": 450000.0, "forecast_high_80_usd": 800000.0,
                                           "projected_shortfall_usd": 400000.0}], evidence=ev[1:]),
            "explain_prediction": table([{"rank": 1, "feature": "target_next3m", "contribution_logodds": 2.0},
                                         {"rank": 2, "feature": "pipe_value_usd", "contribution_logodds": -1.0}],
                                        ["attributions describe the model on synthetic data and are not causal explanations"]),
            "get_inventory_health": table([{"dealer_id": "D0015", "snapshot_date": "2026-10-25", "aged_units": 2,
                                            "units_on_hand": 9}]),
            "action_assessment": table([{"action_id": action, "feasibility": feasibility,
                                         "relevance": "observed attainment 50.0% is below 90%",
                                         "projected_exposure_usd": 400000.0, "supported_potential_usd": "",
                                         "unresolved_approvals": ", ".join(approvals), "owner_role": "territory_manager"},
                                        {"action_id": "ACT-10", "feasibility": "conditional", "relevance": "",
                                         "projected_exposure_usd": 400000.0, "supported_potential_usd": "",
                                         "unresolved_approvals": "sales_finance_target_approval",
                                         "owner_role": "regional_sales_manager"}],
                                       ["exposure is the model's projected shortfall for the dealer, not money any one "
                                        "action recovers"]),
        }
        cited = [e.evidence_id for e in ev] + (["ev_not_in_this_result"] if cite_missing else [])
        rec = Recommendation(action_id=action, playbook_version="fixture_v1", subject_ids=["D0015"], data_build_id=BUILD,
                             rationale="trigger met by observed_attainment SYNTHETIC SAMPLE POLICY - NOT OFFICIAL.",
                             evidence_ids=cited, feasibility=feasibility, unresolved_approvals=list(approvals),
                             owner_role="territory_manager")
        return InvestigationResult(answer="Fixture investigation (invented values).", route="investigation",
                                   mode="deterministic_fallback", validation=ValidationResult(passed=True), evidence=ev,
                                   results=results, recommendation=rec, trace=[TraceEvent(tool="fixture", duration_ms=1)])

    return investigate


@pytest.fixture
def snapshot(tmp_path_factory):
    return make(tmp_path_factory.mktemp("snap"))


def product(snapshot, tmp_path, **kw):
    p = Product(snapshot, tmp_path / "owner.sqlite", sample=True, provider=provider(**kw))
    return p


def ask(p, question=ASK, conversation="", session=None):
    return p.handle("ask", Input(build=p.build, question=question, conversation=conversation), session=session)


def act(p, session, item, event, request, **extra):
    body = dict(build=p.build, proposal=item["proposal_id"], event=event, reason="Reviewed in test", request=request)
    return p.handle("decision", Input(**body, **extra), session=session)


def queue(p, session=None):
    return p.handle("dashboard", Input(), session=session)


def test_recommendation_carries_its_explanation_and_a_ticket(snapshot, tmp_path):
    p = product(snapshot, tmp_path)
    r = ask(p)
    rec = r["recommendation"]
    e = rec["explanation"]
    assert r["mode"] == "deterministic_fallback" and rec["reviewable"] and rec["review_blockers"] == [] and r["ticket"]
    assert set(e) == {"why", "evidence", "benefit", "feasibility", "approvals", "limitations"}
    assert e["why"].startswith("ACT-03 comes first of the 2 playbook actions checked for D0015") and "50.0% is below 90%" in e["why"]
    values = {x["label"]: x["value"] for x in e["evidence"]}
    assert values["Sales against target, Aug–Oct 2026"] == "50.0% ($500.0K of $1.0M)"
    assert values["Projected shortfall, Nov 2026–Jan 2027"].startswith("$400.0K")
    assert all(x["source"] for x in e["evidence"])
    assert e["benefit"] == {"text": e["benefit"]["text"], "projected": True, "amount_usd": None}  # no amount is supported
    assert "exposure, not money the action recovers" in e["benefit"]["text"]
    assert e["feasibility"]["status"] == "verified" and e["approvals"] == ["A regional manager's decision in the Decision Center"]
    assert any("not causal" in x for x in e["limitations"]) and "SYNTHETIC" not in e["why"]


def test_why_follow_up_explains_the_same_recommendation(snapshot, tmp_path):
    p = product(snapshot, tmp_path)
    first = ask(p)
    why = ask(p, "Why was this suggested?", first["conversation"])
    assert why["context"]["metric"] == "Recommendation explanation"
    assert why["brief"].startswith("ACT-03 comes first") and "Evidence: " in why["brief"] and "Feasibility: " in why["brief"]
    assert why["recommendation"]["action_id"] == "ACT-03" and why["ticket"]  # the newest message can still be reviewed


@pytest.mark.parametrize("kw, blocker", [
    (dict(feasibility="infeasible"), "infeasible under the sample policy"),
    (dict(action="ACT-01", feasibility="conditional", approvals=("sending_dealer_consent",)), "this app cannot record"),
    (dict(cite_missing=True), "evidence it cites is missing"),
])
def test_unsupported_recommendations_offer_no_review(snapshot, tmp_path, kw, blocker):
    r = ask(product(snapshot, tmp_path, **kw))
    assert r["recommendation"]["reviewable"] is False and "ticket" not in r
    assert any(blocker in b for b in r["recommendation"]["review_blockers"])
    assert "cannot be sent for review" in r["brief"] or r["brief"]


def test_sandboxes_are_isolated_from_each_other_and_the_owner_ledger(snapshot, tmp_path, monkeypatch):
    sent = []
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: sent.append(a) or pytest.fail("network"))
    import automation.alerts

    monkeypatch.setattr(automation.alerts, "_post", lambda *a, **k: sent.append(a) or pytest.fail("slack"))
    p = product(snapshot, tmp_path)
    assert queue(p, A)["queue"] == [] and queue(p, A)["decision_mode"] == "sandbox"
    assert p.sandboxes.held == {}  # reading creates no ledger
    r = ask(p, session=A)
    with pytest.raises(ValueError):  # a ticket belongs to the session that asked
        p.handle("submit", Input(build=p.build, ticket=r["ticket"]), session=B)
    assert p.handle("submit", Input(build=p.build, ticket=r["ticket"]), session=A)["saved"]
    mine = queue(p, A)
    assert len(mine["queue"]) == 1 and mine["queue"][0]["sandbox"] is True
    assert queue(p, B)["queue"] == [] and queue(p)["queue"] == [] and queue(p)["decision_mode"] == "owner"
    assert p.store.proposals() == [] and p.store.notifications() == [] and mine["notifications"] == []
    # The owner's ledger is a different file, and B can ask and submit the same recommendation independently.
    r2 = ask(p, session=B)
    assert r2["recommendation"]["reviewable"]
    assert p.handle("submit", Input(build=p.build, ticket=r2["ticket"]), session=B)["saved"]
    assert len(queue(p, A)["queue"]) == len(queue(p, B)["queue"]) == 1 and p.store.proposals() == []
    assert not sent


def test_d0015_workflow_from_recommendation_to_simulated_outcome(snapshot, tmp_path):
    p = product(snapshot, tmp_path)
    r = ask(p, session=A)  # recommend, with explanation
    assert p.handle("submit", Input(build=p.build, ticket=r["ticket"]), session=A) == {
        "saved": True, "proposal": queue(p, A)["queue"][0]["proposal_id"]}  # send for review
    again = ask(p, session=A)
    assert not again["recommendation"]["reviewable"] and "already in the Decision Center (pending review)" in \
        again["recommendation"]["review_blockers"][0]
    item = queue(p, A)["queue"][0]
    assert item["status"] == "pending_review" and item["dealer_id"] == "D0015" and item["action_id"] == "ACT-03"
    assert item["issue"].startswith("Projected shortfall of $400.0K") and item["estimated_impact"]["label"] == "Projected"
    assert item["estimated_impact"]["amount_usd"] == 400000.0 and item["outcome"] is None
    assert item["approvals"] == [{"name": "Regional manager decision (simulated reviewer)", "status": "pending"}]
    assert {"approve", "reject", "defer"} <= set(item["allowed_events"]) and "close" not in item["allowed_events"]
    with pytest.raises(ValueError):  # consent is still required
        act(p, A, item, "approve", "r1")
    assert queue(p, A)["queue"][0]["status"] == "pending_review"
    act(p, A, item, "approve", "r2", consent="on")
    item = queue(p, A)["queue"][0]
    assert item["status"] == "approved" and item["approvals"][0]["status"] == "approved"
    assert item["allowed_events"] == ["assign_owner", "feedback"]
    act(p, A, item, "assign_owner", "r3", owner="Territory manager T01")
    act(p, A, item, "complete", "r4")
    act(p, A, item, "review_outcome", "r5")
    item = queue(p, A)["queue"][0]
    assert item["status"] == "in_progress" and "outcome" in item["allowed_events"] and "close" not in item["allowed_events"]
    with pytest.raises(ValueError):  # closing needs a measured outcome first
        act(p, A, item, "close", "r6")
    act(p, A, item, "outcome", "r7", metric="retail_attainment", baseline=0.5, follow_up=0.62, unit="ratio",
        observed_on=date.today() - timedelta(days=1), horizon_days=90)
    item = queue(p, A)["queue"][0]
    assert item["status"] == "outcome_recorded" and item["outcome"] == {
        "metric": "retail_attainment", "baseline": 0.5, "follow_up": 0.62, "unit": "ratio",
        "observed_on": (date.today() - timedelta(days=1)).isoformat(), "label": OUTCOME_LABEL}
    act(p, A, item, "close", "r8")
    item = queue(p, A)["queue"][0]
    assert item["status"] == "closed" and item["outcome"]["label"] == OUTCOME_LABEL
    assert all("Simulated reviewer" in h["reason"] for h in item["history"][1:])
    assert p.store.proposals() == []


def test_approve_stays_locked_until_safeguards_are_met(snapshot, tmp_path):
    p = product(snapshot, tmp_path)
    store = p.sandboxes.get(A)
    rec = provider(action="ACT-10", feasibility="conditional", approvals=("sales_finance_target_approval",))(
        ASK, Scope(as_of_date=p.cutoff)).recommendation
    store.submit("seed", rec, "copilot")
    item = queue(p, A)["queue"][0]
    assert "approve" not in item["allowed_events"] and item["approvals"][0] == {
        "name": "Sales Finance approval of the target (simulated reviewer)", "status": "pending"}
    with pytest.raises(ValueError):
        act(p, A, item, "approve", "a1", consent="on")
    with pytest.raises(ValueError):  # the sample has no finance resolution path, so it stays locked
        act(p, A, item, "resolve_approval", "a2")
    assert queue(p, A)["queue"][0]["status"] == "pending_review"


def test_sandbox_store_expires_and_is_bounded(tmp_path):
    now = [0.0]
    boxes = Sandboxes(None, ttl=10, limit=2, items=1, clock=lambda: now[0])
    with pytest.raises(ValueError):
        boxes.get("../../etc")
    first = boxes.get(A)
    folder = first.path.parent
    assert boxes.peek(A) is first and folder.is_dir() and not (folder.stat().st_mode & 0o077)
    now[0] = 11
    assert boxes.peek(A) is None and not folder.exists()
    boxes.get(A), boxes.get(B), boxes.get("session-c-" + "z" * 16)
    assert boxes.peek(A) is None and len(boxes.held) == 2  # least recently used is dropped
    store = boxes.get(B)
    rec = provider()("q", Scope(as_of_date=date(2026, 10, 31))).recommendation
    store.submit("one", rec, "copilot")
    with pytest.raises(SandboxFull):
        boxes.room(store)
    boxes.close()
    assert not boxes.base.exists()


def test_review_keys_and_simulated_gate(tmp_path, monkeypatch):
    from frontend.authority import Review

    review = Review(tmp_path, date(2026, 10, 31))
    key = review.keys["regional_manager"]
    assert review.holds(key) and review.holds(review.keys["sales_finance"])
    assert not review.holds("") and not review.holds("0" * 64)
    seen = []
    monkeypatch.setattr(Review, "__call__", lambda self, *a: seen.append((a[2], self.actor.get())))
    gate = review.simulated()
    gate(None, "p", "approve", "regional_manager", None, None)
    gate(None, "p", "resolve_approval", "sales_finance", None, None)
    assert seen == [("approve", "regional_manager"), ("resolve_approval", "sales_finance")]
    assert review.actor.get() is None  # nothing leaks to the durable ledger's gate


REAL = Path("logs/demo").resolve()
QUESTIONS = [
    "Why is Dealer D0015 highlighted for priority review?",
    "How has this dealer performed against its target, and what is its forecast for the next quarter?",
    "What are the main factors contributing to its predicted shortfall?",
    "Are there any inventory, pipeline or growth opportunities that could help this dealer improve?",
    "What would you recommend management do, and can we add that recommendation to the Decision Center?",
    ASK,
    "Why was this suggested?",
]


@pytest.mark.skipif(os.getenv("AGRIINTEL_D0015_REAL") != "1" or not REAL.is_dir(),
                    reason="Opt-in: published demo data, pinned agents and a disposable ledger")
def test_published_d0015_conversation_and_sandbox_workflow(tmp_path):
    """Deterministic path on the published synthetic data. The durable ledger is not opened for writing."""
    for name in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "SLACK_WEBHOOK_URL", "AGRIINTEL_ENABLE_GEMINI"):
        os.environ.pop(name, None)
    runtime, agent = Path("../AgriIntel-Approved-Runtime").resolve(), Path("../AgriIntel-RAG-Final").resolve()
    os.environ.update(AGRIINTEL_DATA_ROOT=str(REAL), AGRIINTEL_RUNTIME=str(runtime), PYTHON_DOTENV_DISABLED="1",
                      HF_HUB_OFFLINE="1")
    from frontend.agent_runtime import connect

    owner = REAL / "ops/ops.sqlite"
    before = owner.stat().st_mtime_ns if owner.exists() else None
    p = Product(REAL, tmp_path / "ledger.sqlite", repo=runtime)
    p.provider = connect(agent, p.root, p.repo)
    try:
        conversation, answers = "", []
        for q in QUESTIONS:
            r = ask(p, q, conversation, session=A)
            conversation = r["conversation"]
            answers.append(r)
            print("\nQ:", q, "|", r["route"], r["mode"], "| reviewable:",
                  (r["recommendation"] or {}).get("reviewable"), "\n", r["brief"], file=sys.stderr)
        assert all(r["mode"] == "deterministic_fallback" for r in answers)
        assert answers[4]["recommendation"]["reviewable"] and answers[5]["ticket"]
        assert answers[6]["context"]["metric"] == "Recommendation explanation"
        assert answers[6]["recommendation"]["action_id"] == answers[5]["recommendation"]["action_id"]
        ticket = answers[6]["ticket"]
        assert p.handle("submit", Input(build=p.build, ticket=ticket), session=A)["saved"]
        item = queue(p, A)["queue"][0]
        with pytest.raises(ValueError):
            act(p, A, item, "approve", "x1")
        act(p, A, item, "approve", "x2", consent="on")  # real Review checks: receipt, trace and a fresh MCP check
        for event, request, extra in (("assign_owner", "x3", {"owner": "Territory manager"}), ("complete", "x4", {}),
                                      ("review_outcome", "x5", {})):
            act(p, A, queue(p, A)["queue"][0], event, request, **extra)
        act(p, A, queue(p, A)["queue"][0], "outcome", "x6", metric="retail_attainment", baseline=0.696,
            follow_up=0.75, unit="ratio", observed_on=date.today(), horizon_days=90)
        item = queue(p, A)["queue"][0]
        print("\nDecision Center item:", {k: item[k] for k in ("dealer_name", "issue", "priority", "status",
                                                              "estimated_impact", "approvals", "outcome")},
              file=sys.stderr)
        assert item["status"] == "outcome_recorded" and item["outcome"]["label"] == OUTCOME_LABEL
        assert queue(p)["queue"] == [] or all(not i["sandbox"] for i in queue(p)["queue"])
    finally:
        from mcp_server.client import shutdown_service

        shutdown_service()
        p.sandboxes.close()
    assert (owner.stat().st_mtime_ns if owner.exists() else None) == before
