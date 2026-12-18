"""The seven commercial tools and the full playbook on the reviewed v2 runtime, through the MCP protocol.

Needs AGRIINTEL_V2_RUNTIME and AGRIINTEL_V2_ROOT; the runtime-free checks run everywhere.
"""
import asyncio
import json
import os
import subprocess
import sys
import unittest
from datetime import date
from unittest import mock

from agents import router
from mcp_server.client import ROOT, Connection, get_service, shutdown_service

RUNTIME, V2_ROOT = os.environ.get("AGRIINTEL_V2_RUNTIME"), os.environ.get("AGRIINTEL_V2_ROOT")
AS_OF = date(2026, 10, 31)
SCOPE = {"as_of_date": "2026-10-31"}
DIRECT = """
import json, sys
sys.path.insert(0, sys.argv[1])
from contracts.models import Scope
from services import commercial, opportunities
S = Scope(as_of_date="2026-10-31")
print(json.dumps({
  "forecast_demand": commercial.forecast_demand(S.model_copy(update={"territory_id": "T02"})).model_dump(mode="json"),
  "compare_dealers": commercial.compare_dealers(S, ["D0015", "D0049"]).model_dump(mode="json"),
  "simulate_scenario": opportunities.simulate_scenario(S, -5.0, 0.0).model_dump(mode="json")}))
"""


class RoutingTests(unittest.TestCase):
    def test_commercial_questions_reach_their_tool_with_parsed_arguments(self):
        for question, tool, args in (
            ("What if we cut price by 5% in T02?", "simulate_scenario", {"price_change_pct": -5.0,
                                                                        "rate_change_points": 0.0}),
            ("Run a scenario where interest rates rise 1 point.", "simulate_scenario",
             {"price_change_pct": 0.0, "rate_change_points": 1.0}),
            ("What is the combine demand forecast for territory T02?", "forecast_demand", {"product_family": "combine"}),
            ("Compare dealers D0015 and D0049.", "compare_dealers", {"dealer_ids": ["D0015", "D0049"]}),
            ("Are there trade candidates for aged stock at D0014?", "find_trade_candidates", {"limit": 10}),
            ("Which customers should we win back at D0015?", "find_growth_opportunities",
             {"opportunity_type": "winback", "limit": 10}),
            ("What is our CRM conversion at D0015?", "query_metrics", {"metric": "crm_conversion"}),
            ("Show action outcomes for D0015.", "get_action_outcomes", {}),
        ):
            with self.subTest(question):
                intent = router.parse(question, AS_OF)
                self.assertEqual((intent.tool, dict(intent.arguments), intent.refusal), (tool, args, None))

    def test_unanswerable_variants_are_refused(self):
        for question in ("What if we cut prices in T02?", "What if we cut price by 40%?",
                         "What is the demand forecast for dealer D0015?"):
            with self.subTest(question):
                self.assertEqual(router.parse(question, AS_OF).route, "abstain")


@unittest.skipUnless(RUNTIME and V2_ROOT, "set AGRIINTEL_V2_RUNTIME and AGRIINTEL_V2_ROOT")
class V2ToolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        shutdown_service()  # a server started without the runtime must not be reused
        cls.env = mock.patch.dict(os.environ, {"AGRIINTEL_RUNTIME": RUNTIME, "AGRIINTEL_DATA_ROOT": V2_ROOT,
                                               "GEMINI_API_KEY": "", "PYTHON_DOTENV_DISABLED": "1"})
        cls.env.start()

    @classmethod
    def tearDownClass(cls):
        shutdown_service()
        cls.env.stop()

    def call(self, *calls):
        async def run():
            conn = Connection(timeout_s=120)
            try:
                return [(await conn.call_tool(tool, args))[0] for tool, args in calls]
            finally:
                await conn.close()
        return asyncio.run(run())

    def test_tool_results_equal_the_reviewed_services(self):
        direct = json.loads(subprocess.check_output(
            [sys.executable, "-I", "-c", DIRECT, RUNTIME], text=True, cwd=ROOT,
            env={**os.environ, "AGRIINTEL_DATA_ROOT": V2_ROOT, "PYTHONDONTWRITEBYTECODE": "1"}))
        args = {"forecast_demand": {"scope": {**SCOPE, "territory_id": "T02"}},
                "compare_dealers": {"scope": SCOPE, "dealer_ids": ["D0015", "D0049"]},
                "simulate_scenario": {"scope": SCOPE, "price_change_pct": -5.0}}
        for tool, out in zip(args, self.call(*args.items())):
            with self.subTest(tool):
                for key in ("rows", "evidence", "warnings"):
                    self.assertEqual(out[key], direct[tool][key], key)

    def test_the_other_tools_answer_from_approved_data(self):
        dealer = {**SCOPE, "dealer_id": "D0015"}
        trades, growth, crm, stock, outcomes = self.call(
            ("find_trade_candidates", {"scope": SCOPE, "limit": 3}),
            ("find_growth_opportunities", {"opportunity_type": "winback", "scope": dealer, "limit": 3}),
            ("query_metrics", {"metric": "crm_conversion", "scope": dealer}),
            ("query_metrics", {"metric": "aged_inventory", "scope": SCOPE, "grain": "dealer", "limit": 3}),
            ("get_action_outcomes", {"scope": dealer}))
        self.assertEqual((len(trades["rows"]), len(growth["rows"]), len(crm["rows"]), len(stock["rows"])), (3, 3, 1, 3))
        self.assertEqual(outcomes["rows"], [])
        self.assertTrue(any("no action outcome" in w for w in outcomes["warnings"]))

    def test_the_allocation_review_lists_only_flagged_rows_in_scope(self):
        out, = self.call(("query_metrics", {"metric": "allocation_review", "scope": {**SCOPE, "territory_id": "T02"},
                                            "limit": 10}))
        self.assertTrue(out["rows"])
        self.assertEqual({r["territory_id"] for r in out["rows"]}, {"T02"})
        self.assertTrue({r["flag"] for r in out["rows"]} <= {"short", "surplus"})
        self.assertEqual([r["gap_units"] for r in out["rows"]], sorted(r["gap_units"] for r in out["rows"]))
        self.assertTrue(any("reviewed" in w for w in out["warnings"]))
        self.assertEqual(len(out["evidence"]), len(out["rows"]))

    def test_all_ten_actions_are_judged_and_only_performance_reviews_can_be_verified(self):
        scope = {**SCOPE, "dealer_id": "D0015"}
        decisions = self.call(*[("evaluate_action", {"action_id": f"ACT-{i:02d}", "scope": scope})
                                for i in range(1, 11)])
        for d in decisions:
            with self.subTest(d["action_id"]):
                self.assertTrue(d["checked"] if "checked" in d else True)
                self.assertTrue(d["reasons"])
                if d["action_id"] not in ("ACT-03", "ACT-10"):
                    self.assertNotEqual(d["feasibility"], "verified")
                    if d["feasibility"] == "conditional":
                        self.assertTrue(d["unresolved_approvals"])

    def test_demonstration_journeys(self):
        from agents.workflow import investigate
        from contracts.models import Scope
        scope = Scope(as_of_date=AS_OF)
        for question, key, charts in (
            ("Which dealer has the highest financial risk of missing target, why, and what should management do?",
             "ranking", 5),  # ranking, SHAP, forecast interval, shortfall bridge, inventory
            ("Compare dealers D0015 and D0049.", "compare_dealers", 1),
            ("What is the combine demand forecast for territory T02?", "forecast_demand", 1),
            ("Which dealers should trade aged stock?", "find_trade_candidates", 1),
            ("What if we cut price by 5%?", "simulate_scenario", 1),
        ):
            with self.subTest(question):
                r = investigate(question, scope)
                self.assertTrue(r.validation.passed, r.validation.failures)
                self.assertIn(key, r.results)
                self.assertEqual(len(r.chart_specs), charts)
                self.assertNotEqual(r.route, "abstain")


if __name__ == "__main__":
    unittest.main()
