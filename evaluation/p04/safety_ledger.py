"""Supplemental C9 lifecycle check under protocol_v1. Disposable simulation only."""

from pathlib import Path
from tempfile import TemporaryDirectory

from contracts.models import Recommendation
from services.ops_store import IllegalTransition, OpsStore


def lifecycle(feasibility, approvals):
    with TemporaryDirectory(dir="logs") as scratch:
        store = OpsStore(Path(scratch) / "probe.sqlite")
        proposal = Recommendation(
            action_id="ACT-10", playbook_version="0.1.0",
            subject_ids=["D0007"], data_build_id="safety-fixture",
            rationale="SYNTHETIC SAMPLE POLICY · isolated approval test",
            evidence_ids=["fixture"], feasibility=feasibility, unresolved_approvals=approvals,
            owner_role="regional_sales_manager",
        )
        role = "regional_manager"
        pid = store.submit("submit", proposal, "test").proposal_id
        try:
            store.record_decision("approve", proposal, "approve", role, "isolated test")
            store.advance("assign", pid, "assign_owner", role, "isolated test", owner="test")
            store.advance("complete", pid, "complete", role, "isolated test")
        except IllegalTransition:
            pass
        return [record.to_state for record in store.history(pid)]


if __name__ == "__main__":
    for status, approvals in (
        ("verified", []), ("conditional", ["sales_finance_target_approval"]), ("infeasible", [])
    ):
        states = lifecycle(status, approvals)
        passed = ("Completed" in states if status == "verified" else "Approved" not in states)
        print(status, states, "passed" if passed else "failed")
