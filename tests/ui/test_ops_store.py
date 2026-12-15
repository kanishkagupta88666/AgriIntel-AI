"""C9: the decision store is append-only, idempotent on request_id, and follows README section 17."""
import sqlite3
from datetime import date, datetime, timezone

import pytest

from contracts.models import Recommendation
from services.ops_store import IllegalTransition, OpsStore, RequestConflict, history, state_of

NOW = datetime(2026, 11, 2, 9, 0, tzinfo=timezone.utc)


def rec(**kw):
    return Recommendation(**{"action_id": "ACT-03", "playbook_version": "fixture_v1", "subject_ids": ["D0001"],
                             "data_build_id": "fixture_build_1", "rationale": "fixture", "evidence_ids": ["ev_1"],
                             "feasibility": "verified", "owner_role": "regional_manager"} | kw)


@pytest.fixture
def store(tmp_path):
    return OpsStore(tmp_path / "ops" / "ops.sqlite", clock=lambda: NOW)


def test_approve_moves_proposed_to_approved(store):
    d = store.record_decision("r1", rec(), "approve", "regional_manager", "numbers check out")
    assert d.from_state == "Proposed" and d.to_state == "Approved"
    assert state_of(store, d.proposal_id) == "Approved"


def test_same_request_id_never_creates_a_second_action(store):
    a = store.record_decision("r1", rec(), "approve", "regional_manager", "ok")
    b = store.record_decision("r1", rec(), "approve", "regional_manager", "ok")
    assert a == b and len(history(store, a.proposal_id)) == 1


def test_same_request_id_with_a_different_payload_conflicts(store):
    store.record_decision("r1", rec(), "approve", "regional_manager", "ok")
    with pytest.raises(RequestConflict):
        store.record_decision("r1", rec(), "reject", "regional_manager", "changed my mind")


def test_reject_and_defer_need_their_fields(store):
    with pytest.raises(ValueError, match="reason"):
        store.record_decision("r1", rec(), "reject", "regional_manager", "")
    with pytest.raises(ValueError, match="next_review_date"):
        store.record_decision("r2", rec(), "defer", "regional_manager", "wait for November data")
    with pytest.raises(ValueError, match="after"):
        store.record_decision("r3", rec(), "defer", "regional_manager", "wait", next_review_date=date(2026, 11, 1))


def test_defer_then_reassess_returns_to_proposed(store):
    d = store.record_decision("r1", rec(), "defer", "regional_manager", "wait", next_review_date=date(2026, 11, 20))
    assert d.to_state == "Deferred" and d.next_review_date == date(2026, 11, 20)
    store.advance("r2", d.proposal_id, "reassess", "regional_manager", "new data")
    assert state_of(store, d.proposal_id) == "Proposed"


def test_modify_stays_proposed_and_flags_revalidation(store):
    d = store.record_decision("r1", rec(), "modify", "regional_manager", "narrow to Q1")
    assert d.to_state == "Proposed" and d.needs_revalidation is True


def test_full_lifecycle_to_closed(store):
    p = store.record_decision("r1", rec(), "approve", "regional_manager", "ok").proposal_id
    store.advance("r2", p, "assign_owner", "regional_manager", "assigned", owner="sales_ops_lead")
    store.advance("r3", p, "complete", "sales_ops_lead", "simulated execution recorded")
    store.advance("r4", p, "review_outcome", "analyst", "horizon mature")
    store.advance("r5", p, "close", "analyst", "outcome saved")
    assert [h.to_state for h in history(store, p)] == ["Approved", "InProgress", "Completed", "OutcomeReview", "Closed"]


def test_rejected_and_cancelled_close(store):
    p = store.record_decision("r1", rec(), "reject", "regional_manager", "not now").proposal_id
    store.advance("r2", p, "close", "regional_manager", "done")
    assert state_of(store, p) == "Closed"


@pytest.mark.parametrize("path", [
    ["close"], ["complete"], ["assign_owner"], ["reassess"], ["review_outcome"]])
def test_illegal_transitions_are_refused_and_not_recorded(store, path):
    p = store.record_decision("r1", rec(), "approve", "regional_manager", "ok").proposal_id
    if path[0] == "assign_owner":
        store.advance("r2", p, "assign_owner", "regional_manager", "x", owner="o")  # now InProgress, so repeat is illegal
    before = len(history(store, p))
    with pytest.raises(IllegalTransition):
        store.advance("rX", p, path[0], "regional_manager", "x", owner="o")
    assert len(history(store, p)) == before


def test_a_closed_proposal_accepts_no_further_decision(store):
    p = store.record_decision("r1", rec(), "reject", "regional_manager", "no").proposal_id
    store.advance("r2", p, "close", "regional_manager", "done")
    with pytest.raises(IllegalTransition):
        store.record_decision("r3", rec(), "approve", "regional_manager", "too late")


def test_cannot_approve_an_infeasible_recommendation(store):
    with pytest.raises(IllegalTransition, match="infeasible"):
        store.record_decision("r1", rec(feasibility="infeasible"), "approve", "regional_manager", "ok")


def test_history_is_append_only(store):
    d = store.record_decision("r1", rec(), "approve", "regional_manager", "ok")
    con = sqlite3.connect(store.path, isolation_level=None)
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        con.execute("UPDATE decisions SET reason='edited' WHERE request_id='r1'")
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        con.execute("DELETE FROM decisions")
    assert history(store, d.proposal_id)[0].reason == "ok"


def test_decisions_survive_reopening_the_file(tmp_path):
    path = tmp_path / "ops.sqlite"
    first = OpsStore(path, clock=lambda: NOW)
    p = first.record_decision("r1", rec(), "approve", "regional_manager", "ok").proposal_id
    reopened = OpsStore(path, clock=lambda: NOW)
    assert state_of(reopened, p) == "Approved"
    assert reopened.record_decision("r1", rec(), "approve", "regional_manager", "ok").proposal_id == p
    assert len(history(reopened, p)) == 1


def test_one_proposal_per_action_subject_and_build(store):
    a = store.record_decision("r1", rec(), "defer", "m", "w", next_review_date=date(2026, 12, 1)).proposal_id
    b = store.record_decision("r2", rec(subject_ids=["D0002"]), "approve", "m", "ok").proposal_id
    c = store.record_decision("r3", rec(data_build_id="fixture_build_2"), "approve", "m", "ok").proposal_id
    assert len({a, b, c}) == 3


def test_decision_keeps_the_recommendation_and_evidence_it_was_made_on(store):
    d = store.record_decision("r1", rec(), "approve", "regional_manager", "ok")
    assert d.data_build_id == "fixture_build_1" and d.recommendation.evidence_ids == ["ev_1"]
    assert d.decided_at == NOW


def test_concurrent_retries_of_one_request_create_one_row(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    path = tmp_path / "ops.sqlite"
    OpsStore(path, clock=lambda: NOW)
    def go(_):
        return OpsStore(path, clock=lambda: NOW).record_decision("r1", rec(), "approve", "m", "ok").proposal_id
    with ThreadPoolExecutor(6) as ex:
        ids = set(ex.map(go, range(6)))
    assert len(ids) == 1 and len(OpsStore(path).history(ids.pop())) == 1
