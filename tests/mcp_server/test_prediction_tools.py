"""Risk, explanation and ranking tools through the real stdio protocol, against the published interview snapshot."""
import asyncio
import os
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from agents.playbook import judge
from agents.workflow import investigate
from contracts.models import Scope
from mcp_server.client import ToolSession
from services import metrics

ROOT = Path(os.environ.get("AGRIINTEL_DATA_ROOT", "data"))
SCOPE = Scope(as_of_date=date(2026, 10, 31))


def run(fn):
    async def go():
        async with ToolSession() as s:
            return await fn(s)
    return asyncio.run(go())


def have_models() -> bool:
    try:
        metrics.rank_risks(SCOPE, 1)
        return True
    except Exception:
        return False


@unittest.skipUnless((ROOT / "gold" / "active.json").exists() and have_models(), "no snapshot with models")
class PredictionToolTests(unittest.TestCase):
    def test_rank_predict_and_explain_via_mcp_equal_direct_calls(self):
        d_rank, d_pred = metrics.rank_risks(SCOPE, 5), metrics.predict_dealer_risk(SCOPE)
        pid = d_rank.rows[0]["prediction_id"]
        d_exp = metrics.explain_prediction(pid, top=4)
        v_rank = run(lambda s: s.metric("rank_risks", SCOPE, limit=5))
        v_pred = run(lambda s: s.metric("predict_dealer_risk", SCOPE))
        v_exp = run(lambda s: s.explain(pid, top=4))
        for via, direct in ((v_rank, d_rank), (v_pred, d_pred), (v_exp, d_exp)):
            self.assertEqual(via.model_dump(mode="json"), direct.model_dump(mode="json"))
        self.assertEqual({e.evidence_class for e in v_pred.evidence}, {"prediction"})
        self.assertEqual({e.evidence_class for e in v_exp.evidence}, {"attribution"})
        self.assertTrue(all(e.model_id for e in v_rank.evidence + v_exp.evidence))

    def test_ranking_by_provisional_score_preserves_projected_shortfall(self):
        rows = run(lambda s: s.metric("rank_risks", SCOPE, limit=10)).rows
        order = [(-r["expected_shortfall_usd"], -r["projected_shortfall_usd"], r["dealer_id"]) for r in rows]
        self.assertEqual(order, sorted(order))
        for r in rows:  # the contract's definition, recomputed
            self.assertAlmostEqual(r["projected_shortfall_usd"], max(r["target_usd"] - r["forecast_revenue_usd"], 0), 1)

    def test_unknown_prediction_id_is_an_error(self):
        async def go(s):
            try:
                await s.explain("pred_does_not_exist")
            except Exception as e:
                return type(e).__name__
        self.assertEqual(run(go), "ToolError")

    def test_investigation_ranks_by_the_verified_shortfall_and_labels_predictions(self):
        with mock.patch("agents.workflow.llm_available", return_value=False):
            r = investigate("Which dealerships have a priority risk of missing targets, and what should management do?", SCOPE)
        direct = metrics.rank_risks(SCOPE, 5)
        self.assertEqual(r.route, "investigation")
        self.assertEqual([x["dealer_id"] for x in r.results["rank_risks"].rows], [x["dealer_id"] for x in direct.rows])
        self.assertIn("MODEL-PROJECTED", r.answer)
        self.assertTrue(any(e.evidence_class == "prediction" for e in r.evidence))
        self.assertEqual(r.chart_specs[0].y, ["projected_shortfall_usd"])

    def test_dealer_investigation_adds_the_explanation(self):
        top = metrics.rank_risks(SCOPE, 1).rows[0]["dealer_id"]
        with mock.patch("agents.workflow.llm_available", return_value=False):
            r = investigate(f"Why is {top} at risk of missing its target and what should we do?", SCOPE)
        self.assertIn("explain_prediction", r.results)
        self.assertEqual(r.recommendation.subject_ids, [top])
        self.assertIn("model_forecast", r.recommendation.rationale)


class ForecastTriggerTests(unittest.TestCase):
    fixture_ok = {"dealer_id": "fixture_d", "retail_attainment": 1.05}
    fixture_pred = {"risk_probability": 0.92, "projected_shortfall_usd": 1_200_000.0}

    def test_model_forecast_overrides_a_comfortable_observed_attainment(self):
        self.assertEqual(judge("ACT-10", self.fixture_ok)["variant"], "monitor")
        with_pred = judge("ACT-10", self.fixture_ok, self.fixture_pred)
        self.assertEqual((with_pred["variant"], with_pred["feasibility"]), ("review_target", "conditional"))
        self.assertEqual(judge("ACT-03", self.fixture_ok, self.fixture_pred)["trigger_basis"], ["model_forecast"])
        self.assertEqual(judge("ACT-03", self.fixture_ok, self.fixture_pred)["feasibility"], "verified")

    def test_low_risk_or_zero_shortfall_is_not_a_trigger(self):
        for pred in ({"risk_probability": 0.2, "projected_shortfall_usd": 5e5},
                     {"risk_probability": 0.9, "projected_shortfall_usd": 0.0}):
            self.assertEqual(judge("ACT-03", self.fixture_ok, pred)["feasibility"], "infeasible")
