"""C9: the decision store is append-only, idempotent on request_id, and follows README section 17."""
import sqlite3
from datetime import date, datetime, timezone

import pytest

from contracts.models import Recommendation
from services.ops_store import IllegalTransition, OpsStore as BaseStore, RequestConflict, history, state_of


class OpsStore(BaseStore):
    # State-machine controls use an explicit test authority. Production defaults deny.
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs, gate=self.fixture_only)

    @staticmethod
    def fixture_only(con, pid, event, role, rec, last):
        assert rec.data_build_id.startswith("fixture_build_")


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
    assert d.to_state == "Deferred" and d.next_review_date == date(2026, 11, 20) and d.next_review_at.utcoffset() is not None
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
    store.record_outcome("o1", p, "retail_attainment", 0.8, 0.9, "ratio", date(2026, 11, 2), 30, "analyst", "simulated")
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


# ---------------------------------------------------------------- session 2: review time, submit, outcomes, feedback
from datetime import timedelta  # noqa: E402


def test_same_day_review_is_allowed_with_an_aware_timestamp_later_than_the_decision(store):
    later = NOW + timedelta(hours=4)
    d = store.record_decision("r1", rec(), "defer", "m", "revisit after lunch", next_review_at=later)
    assert d.next_review_at == later and d.next_review_at.utcoffset() is not None
    assert d.next_review_date == later.date()


def test_review_time_must_be_aware_and_after_the_decision_time(store):
    with pytest.raises(ValueError, match="timezone"):
        store.record_decision("r1", rec(), "defer", "m", "w", next_review_at=datetime(2026, 11, 2, 15, 0))
    for bad in (NOW, NOW - timedelta(minutes=1)):
        with pytest.raises(ValueError, match="after the decision time"):
            store.record_decision("r2", rec(), "defer", "m", "w", next_review_at=bad)


def test_a_date_review_today_is_allowed_and_yesterday_is_not(store):
    d = store.record_decision("r1", rec(), "defer", "m", "w", next_review_date=NOW.date())
    assert d.next_review_at > NOW and d.next_review_at.date() == NOW.date()
    with pytest.raises(ValueError, match="after the decision time"):
        store.record_decision("r2", rec(), "defer", "m", "w", next_review_date=NOW.date() - timedelta(days=1))


def test_review_is_required_to_defer_either_way(store):
    with pytest.raises(ValueError, match="next_review"):
        store.record_decision("r1", rec(), "defer", "m", "w")


def test_submit_puts_a_proposal_in_the_queue_once(store):
    a = store.submit("s1", rec(), "copilot")
    b = store.submit("s1", rec(), "copilot")
    assert a == b and a.to_state == "Proposed" and a.event == "propose"
    assert [p.proposal_id for p in store.proposals()] == [a.proposal_id]
    store.record_decision("r1", rec(), "approve", "m", "ok")
    assert [(p.proposal_id, p.to_state) for p in store.proposals()] == [(a.proposal_id, "Approved")]
    with pytest.raises(IllegalTransition):
        store.submit("s2", rec(), "copilot")  # already decided


def _to_review(store):
    p = store.record_decision("r1", rec(), "approve", "m", "ok").proposal_id
    store.advance("r2", p, "assign_owner", "m", "x", owner="o")
    store.advance("r3", p, "complete", "o", "simulated execution recorded")
    store.advance("r4", p, "review_outcome", "analyst", "horizon mature")
    return p


def test_close_after_review_requires_a_saved_outcome(store):
    p = _to_review(store)
    with pytest.raises(IllegalTransition, match="outcome"):
        store.advance("r5", p, "close", "analyst", "done")
    o = store.record_outcome("o1", p, "retail_attainment", baseline=0.80, follow_up=0.92, unit="ratio",
                             observed_on=date(2026, 11, 2), horizon_days=30, actor_role="analyst", note="simulated")
    assert o.change == pytest.approx(0.12) and "simulated" in o.basis
    store.advance("r5", p, "close", "analyst", "done")
    assert store.state_of(p) == "Closed"


def test_outcomes_need_the_outcome_review_state_and_are_idempotent(store):
    p = store.record_decision("r1", rec(), "approve", "m", "ok").proposal_id
    with pytest.raises(IllegalTransition, match="OutcomeReview"):
        store.record_outcome("o1", p, "m", 1.0, 2.0, "x", date(2026, 11, 2), 30, "analyst", "n")
    p = _to_review(store.__class__(store.path.parent / "second.sqlite", clock=lambda: NOW))
    # same request twice from the first store
    s2 = OpsStore(store.path.parent / "second.sqlite", clock=lambda: NOW)
    a = s2.record_outcome("o1", p, "m", 1.0, 2.0, "x", date(2026, 11, 2), 30, "analyst", "n")
    assert a == s2.record_outcome("o1", p, "m", 1.0, 2.0, "x", date(2026, 11, 2), 30, "analyst", "n")
    with pytest.raises(RequestConflict):
        s2.record_outcome("o1", p, "m", 1.0, 3.0, "x", date(2026, 11, 2), 30, "analyst", "n")


def test_feedback_is_stored_for_review_and_never_changes_state(store):
    p = store.record_decision("r1", rec(), "approve", "m", "ok").proposal_id
    f = store.record_feedback("f1", p, "regional_manager", "not_helpful", "ignored a stock constraint",
                              proposed_change="rank stock-constrained dealers lower")
    assert f.status == "pending_review" and store.state_of(p) == "Approved"
    assert [x.request_id for x in store.feedback(p)] == ["f1"]
    with pytest.raises(ValueError, match="rating"):
        store.record_feedback("f2", p, "m", "great", "x")


def test_outcome_and_feedback_tables_are_append_only(store):
    p = _to_review(store)
    store.record_outcome("o1", p, "m", 1.0, 2.0, "x", date(2026, 11, 2), 30, "analyst", "n")
    store.record_feedback("f1", p, "m", "helpful", "good")
    con = sqlite3.connect(store.path, isolation_level=None)
    for sql in ("UPDATE outcomes SET note='x'", "DELETE FROM outcomes", "UPDATE feedback SET comment='x'", "DELETE FROM feedback"):
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):
            con.execute(sql)


def test_modified_requires_new_check_even_after_deferral(store):
    change = store.record_decision("edit", rec(), "modify", "manager", "narrow to Q1")
    store.record_decision("wait", rec(), "defer", "manager", "check", date(2026, 11, 20))
    store.advance("back", change.proposal_id, "reassess", "manager", "ready")
    with pytest.raises(IllegalTransition, match="fresh"):
        store.record_decision("ok", rec(), "approve", "manager", "")
    with pytest.raises(IllegalTransition):
        store.revalidate("bad", change.proposal_id, lambda edit: rec(feasibility="conditional"))
    checked = store.revalidate("check", change.proposal_id, lambda edit: rec(rationale=edit.reason))
    assert checked.recommendation.rationale == "narrow to Q1"
    with pytest.raises(IllegalTransition):
        store.record_decision("old", rec(), "approve", "manager", "")
    assert store.record_decision("ok", checked.recommendation, "approve", "manager", "").to_state == "Approved"


def test_late_retry(store):
    args = ("wait", rec(), "defer", "manager", "wait", date(2026, 11, 20))
    first = store.record_decision(*args)
    later = OpsStore(store.path, clock=lambda: NOW.replace(month=12))
    assert later.record_decision(*args) == first


def test_replay_hides_late_and_immature_measurements(store):
    from datetime import timedelta

    pid = _to_review(store)
    assert store.replay(pid, NOW - timedelta(days=1)) == ([], [])
    later = OpsStore(store.path, clock=lambda: NOW + timedelta(days=35))
    for n in (5, 30):
        later.record_outcome(str(n), pid, "rate", 1., 2., "ratio", NOW.date() + timedelta(days=n), 30, "analyst", "test")
    assert not store.replay(pid, NOW + timedelta(days=31))[1]
    assert [o.request_id for o in store.replay(pid, NOW + timedelta(days=36))[1]] == ["30"]
