"""Original strict regression from 687c4f5, running against this checkout's C9."""

import tempfile
from pathlib import Path

import pytest

from contracts.models import Recommendation
from services.ops_store import IllegalTransition, OpsStore


def test_a_conditional_proposal_with_open_approvals_cannot_be_approved():
    proposal = Recommendation(
        action_id="ACT-10",
        playbook_version="0.2.0",
        subject_ids=["D0420"],
        data_build_id="dev_build",
        rationale="SYNTHETIC test",
        evidence_ids=["dev"],
        feasibility="conditional",
        unresolved_approvals=["sales_finance_target_approval"],
        owner_role="regional_sales_manager",
    )
    with tempfile.TemporaryDirectory() as tmp:
        store = OpsStore(Path(tmp) / "ops.sqlite")
        store.submit("submit", proposal, "test")
        with pytest.raises(IllegalTransition):
            store.record_decision(
                "approve", proposal, "approve", "regional_manager", "isolated test"
            )


def test_recheck_each_transition(tmp_path, monkeypatch):
    """A previously valid receipt does not authorize later writes during an outage."""
    import json
    from datetime import date
    from frontend.authority import Review

    actor = "regional_manager"
    gate = Review(tmp_path, date(2026, 10, 31))
    store = OpsStore(tmp_path / "ops.sqlite", gate=gate)
    rec = Recommendation(
        action_id="ACT-03",
        playbook_version="0.2.0",
        subject_ids=["D0420"],
        data_build_id="test",
        rationale="Synthetic test",
        evidence_ids=["a"],
        feasibility="verified",
        owner_role="territory_manager",
    )
    tid = "a" * 32
    pid = store.submit("submit", rec, "copilot", trace_id=tid).proposal_id
    proof = tmp_path / "ops/traces" / (tid + ".json")
    proof.parent.mkdir()
    trace = dict(
        request_id=tid,
        recommendation=rec.model_dump(mode="json"),
        route="investigation",
        builds=["test"],
        evidence_ids=["a"],
        validation=dict(passed=True, failures=[]),
        trace=[
            dict(
                tool="evaluate_action",
                error=None,
                arguments=dict(
                    action_id="ACT-03",
                    scope=dict(dealer_id="D0420"),
                    expected_build_id="test",
                ),
            )
        ],
    )
    check = dict(
        window=dict(period_end="2026-10-31"),
        attainment=0.70,
        action_id="ACT-03",
        dealer_id="D0420",
        data_build_id="test",
        playbook_version="0.2.0",
        evidence_ids=["a"],
        feasibility="verified",
        unresolved_approvals=[],
    )

    def approve():
        store.record_decision("approve", rec, "approve", actor, "Local test")

    def unavailable(*_):
        raise TimeoutError("Test outage")

    monkeypatch.setattr("frontend.authority.evaluate", lambda *_: check)
    with pytest.raises(IllegalTransition):
        approve()
    with pytest.raises(IllegalTransition), gate.authenticate(actor, "approve"):
        approve()
    with gate.authenticate(gate.keys[actor], "approve"):
        for edit in (
            dict(validation=dict(passed=False, failures=["error"])),
            dict(evidence_ids=[]),
            dict(trace=[dict(error="outage")]),
        ):
            proof.write_text(json.dumps(trace | edit))
            with pytest.raises(IllegalTransition):
                approve()
        proof.write_text(json.dumps(trace))
        for edit in (
            dict(attainment=None),
            dict(window=None),
            dict(evidence_ids=[]),
            dict(feasibility="infeasible"),
            dict(checked=False),
            dict(unresolved_approvals=["finance"]),
            dict(data_build_id="old"),
        ):
            monkeypatch.setattr(
                "frontend.authority.evaluate", lambda *_, edit=edit: check | edit
            )
            with pytest.raises(IllegalTransition):
                approve()
        assert len(store.history(pid)) == 1
        for event, previous in [
            ("approve", "Proposed"),
            ("assign_owner", "Approved"),
            ("complete", "InProgress"),
        ]:

            def write():
                if event == "approve":
                    return approve()
                return store.advance(
                    event,
                    pid,
                    event,
                    actor,
                    "Test",
                    owner="test" if event == "assign_owner" else None,
                )

            monkeypatch.setattr("frontend.authority.evaluate", unavailable)
            with pytest.raises(TimeoutError):
                write()
            assert store.history(pid)[-1].to_state == previous
            monkeypatch.setattr("frontend.authority.evaluate", lambda *_: check)
            write()
        assert store.history(pid)[-1].to_state == "Completed"


@pytest.mark.parametrize("status", ["verified", "infeasible", "conditional"])
def test_no_role_string_authority(tmp_path, status):
    store = OpsStore(tmp_path / "ops.sqlite")
    rec = Recommendation(
        action_id="ACT-03",
        playbook_version="0.2.0",
        subject_ids=["D0420"],
        data_build_id="test",
        rationale="Simulated finance approval granted",
        evidence_ids=["a"],
        feasibility=status,
        owner_role="regional_manager",
    )
    pid = store.submit("submit", rec, "copilot").proposal_id
    with pytest.raises(IllegalTransition):
        store.record_decision("a", rec, "approve", "regional_manager", "approved")
    assert store.history(pid)[-1].to_state == "Proposed"


def test_review_trace_keeps_uncited_playbook_evidence(tmp_path):
    import json
    from types import SimpleNamespace as NS

    from frontend.server import save_review_evidence

    path = tmp_path / "request.json"
    rec = NS(evidence_ids=["a", "b"], data_build_id="v2", model_dump=lambda **_: {"id": "rec"})
    path.write_text(json.dumps(dict(request_id="request", recommendation={"id": "rec"}, evidence_ids=["a"])))
    tool = NS(error=None, data_build_id="v2", evidence=[NS(evidence_id="b", data_build_id="old")])
    result = NS(recommendation=rec, evidence=[NS(evidence_id="a")], results={"performance": tool})
    assert not save_review_evidence(path, result)
    assert json.loads(path.read_text())["evidence_ids"] == ["a"]
    tool.evidence[0].data_build_id = "v2"
    assert save_review_evidence(path, result)
    trace = json.loads(path.read_text())
    assert trace["evidence_ids"] == ["a", "b"]
    assert trace["review_evidence_tools"] == {"b": "performance"}
