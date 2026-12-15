"""Metric and playbook tools through the real stdio protocol, compared with direct service calls
(real published snapshot: the interview-scale synthetic build). Skipped only if no snapshot is published."""
import asyncio
import json
import os
import unittest
from datetime import date
from pathlib import Path

from agents.playbook import judge
from contracts.models import Scope
from mcp_server.client import ToolSession
from services import metrics

ROOT = Path(os.environ.get("AGRIINTEL_DATA_ROOT", "data"))
SCOPE = Scope(as_of_date=date(2026, 10, 31))


def run(coro_fn):
    async def go():
        async with ToolSession() as s:
            return await coro_fn(s)
    return asyncio.run(go())


@unittest.skipUnless((ROOT / "gold" / "active.json").exists(), "no snapshot published")
class MetricToolTests(unittest.TestCase):
    def test_dealer_performance_via_mcp_equals_direct_service_call(self):
        direct = metrics.get_dealer_performance(SCOPE)
        via = run(lambda s: s.metric("get_dealer_performance", SCOPE))
        self.assertEqual(via.data_build_id, direct.data_build_id)
        self.assertEqual(via.model_dump(mode="json"), direct.model_dump(mode="json"))

    def test_sales_and_inventory_via_mcp_equal_direct_calls(self):
        scope = SCOPE.model_copy(update={"dealer_id": metrics.get_dealer_performance(SCOPE).rows[0]["dealer_id"]})
        d1, d2 = metrics.get_sales_metrics(scope, "month"), metrics.get_inventory_health(scope)
        v1 = run(lambda s: s.metric("get_sales_metrics", scope, grain="month"))
        v2 = run(lambda s: s.metric("get_inventory_health", scope))
        self.assertEqual(v1.model_dump(mode="json"), d1.model_dump(mode="json"))
        self.assertEqual(v2.model_dump(mode="json"), d2.model_dump(mode="json"))

    def test_evidence_ids_match_between_mcp_and_direct(self):
        direct = metrics.get_dealer_performance(SCOPE)
        via = run(lambda s: s.metric("get_dealer_performance", SCOPE))
        self.assertEqual([e.evidence_id for e in via.evidence], [e.evidence_id for e in direct.evidence])

    def test_unknown_dealer_is_an_error_not_an_empty_success(self):
        async def go(s):
            try:
                await s.metric("get_dealer_performance", SCOPE.model_copy(update={"dealer_id": "NOPE"}))
            except Exception as e:
                return type(e).__name__, s.trace[-1].error
        name, traced = run(go)
        self.assertEqual(name, "ToolError")
        self.assertTrue(traced)

    def test_pinned_build_mismatch_is_rejected(self):
        async def go(s):
            try:
                await s.call("get_dealer_performance", scope=SCOPE.model_dump(mode="json"),
                             expected_build_id="syn-not-the-published-build")
            except Exception as e:
                return str(e)
        self.assertIn("snapshot_changed", run(go))

    def test_session_pins_the_first_build_id(self):
        async def go(s):
            await s.metric("get_dealer_performance", SCOPE)
            return s.data_build_id
        self.assertEqual(run(go), metrics.get_dealer_performance(SCOPE).data_build_id)

    def test_evaluate_action_via_mcp_matches_direct_and_uses_real_dealer_data(self):
        rows = metrics.get_dealer_performance(SCOPE).rows
        dealer = next(r["dealer_id"] for r in rows if r["retail_attainment"] is not None
                      and r["retail_attainment"] < 0.9)
        scope = SCOPE.model_copy(update={"dealer_id": dealer})
        from agents.playbook import evaluate_action
        direct, _ = evaluate_action("ACT-03", scope)
        via = run(lambda s: s.evaluate_action("ACT-03", scope))
        self.assertEqual(json.loads(json.dumps(direct, default=str)), via)
        self.assertEqual(via["feasibility"], "verified")


class PlaybookJudgementTests(unittest.TestCase):
    """Pure decisions on invented rows (fixture_*)."""
    fixture_low = {"dealer_id": "fixture_d1", "retail_attainment": 0.62}
    fixture_ok = {"dealer_id": "fixture_d2", "retail_attainment": 1.04}
    fixture_no_target = {"dealer_id": "fixture_d3", "retail_attainment": None}

    def test_act03(self):
        self.assertEqual(judge("ACT-03", self.fixture_low)["feasibility"], "verified")
        self.assertEqual(judge("ACT-03", self.fixture_ok)["feasibility"], "infeasible")
        self.assertEqual(judge("ACT-03", self.fixture_no_target)["feasibility"], "conditional")
        self.assertEqual(judge("ACT-03", None)["feasibility"], "infeasible")

    def test_act10(self):
        ok, low, none = (judge("ACT-10", r) for r in (self.fixture_ok, self.fixture_low, self.fixture_no_target))
        self.assertEqual((ok["variant"], ok["feasibility"], ok["unresolved_approvals"]), ("monitor", "verified", []))
        for r in (low, none):
            self.assertEqual((r["variant"], r["feasibility"]), ("review_target", "conditional"))
            self.assertEqual(r["unresolved_approvals"], ["sales_finance_target_approval"])
        self.assertEqual(judge("ACT-10", None)["feasibility"], "infeasible")  # no dealer row: nothing to act on

    def test_missing_prerequisite_is_never_verified(self):
        for action in ("ACT-03", "ACT-10"):
            for row in (None, self.fixture_no_target):
                self.assertNotEqual(judge(action, row)["feasibility"], "verified", (action, row))

    def test_unimplemented_actions_are_rejected_not_faked(self):
        with self.assertRaises(ValueError):
            judge("ACT-01", self.fixture_low)

    def test_verified_never_carries_open_approvals(self):
        for action in ("ACT-03", "ACT-10"):
            for row in (None, self.fixture_low, self.fixture_ok, self.fixture_no_target):
                r = judge(action, row)
                if r["feasibility"] == "verified":
                    self.assertEqual(r["unresolved_approvals"], [])
