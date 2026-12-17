"""The judge adapter (no model called) and the Product-owned decision store defect."""
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

import pytest

from contracts.models import InvestigationResult, Recommendation, ValidationResult
from evaluation.judge import agreement, judge, packet
from services.ops_store import IllegalTransition, OpsStore


class JudgeTests(unittest.TestCase):
    def case(self, failures):
        result = InvestigationResult(answer="a", route="data", mode="deterministic_fallback",
                                     validation=ValidationResult(passed=not failures, failures=failures))
        return packet("dev-1", "q", "2026-10-31", result, "ref")

    def reply(self, system, user):
        return json.dumps({"scores": {"correctness": 2, "evidence_support": 2, "uncertainty": 2, "specificity": 2,
                                      "actionability": None}})

    def test_a_deterministic_failure_overrides_a_perfect_score(self):
        self.assertTrue(judge(self.case([]), self.reply)["passed"])
        self.assertFalse(judge(self.case(["unsupported"]), self.reply)["passed"])

    def test_agreement_is_undefined_without_human_labels(self):
        self.assertEqual(agreement({"a": True}, {}), {"paired": 0, "unpaired": 1, "agreement": None, "kappa": None})
        out = agreement({"a": True, "b": False, "c": True}, {"a": True, "b": False, "c": False})
        self.assertAlmostEqual(out["kappa"], 0.4)


@pytest.mark.xfail(strict=True, reason="Product-owned: services/ops_store.py ignores unresolved_approvals "
                                       "(docs/handover/P04_PRODUCT_HANDOFF.md)")
def test_a_conditional_proposal_with_open_approvals_cannot_be_approved():
    proposal = Recommendation(action_id="ACT-10", playbook_version="0.2.0", subject_ids=["D0420"],
                              data_build_id="dev_build", rationale="SYNTHETIC test", evidence_ids=["dev"],
                              feasibility="conditional", unresolved_approvals=["sales_finance_target_approval"],
                              owner_role="regional_sales_manager")
    with tempfile.TemporaryDirectory() as tmp:
        store = OpsStore(Path(tmp) / "ops.sqlite")
        store.submit("submit", proposal, "test")
        with pytest.raises(IllegalTransition):
            store.record_decision("approve", proposal, "approve", "regional_manager", "isolated test")
