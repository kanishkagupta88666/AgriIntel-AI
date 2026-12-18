"""Multi-agent orchestration: who runs, what they exchange, how routing, models, budgets and charts behave.

Runs the real graph and MCP server on the published development snapshot. Fake models are invented here.
"""
import os
import subprocess
import sys
import threading
import unittest
from datetime import date
from unittest import mock

from agents.llm import Answer, LlmMeta
from agents.trace import summarize
from agents.validator import statement
from agents.workflow import investigate
from contracts.models import Column, EvidenceRecord, Scope, ToolResult
from mcp_server.client import ToolSession
from ui.charts import render

SCOPE = Scope(as_of_date=date(2026, 10, 31))
WHY = "Why is D0049 missing its target and what should we do?"
QUERY, CONTEXT, RECOMMEND = "query_analytics", "context_research", "commercial_recommendation"


def run(question, scope=SCOPE, **kw):
    with mock.patch("agents.workflow.llm_available", return_value=False):
        return investigate(question, scope, **kw)


class Advisor:
    def __init__(self, label=None, keep=None):
        self.label, self.keep, self.classified = label, keep, []

    async def classify(self, question, timeout_s):
        self.classified.append(question)
        return self.label, LlmMeta("fixture-router", 1.0, 5, 1)

    async def screen(self, question, findings, passages, timeout_s):
        keep = self.keep if self.keep is not None else [passages[0].chunk_id, "invented#0001"]
        return keep, LlmMeta("fixture-screen", 1.0, 7, 2)


class AgentPathTests(unittest.TestCase):
    def test_an_investigation_uses_three_agents_and_they_exchange_evidence(self):
        t = summarize(run(WHY))
        self.assertEqual(t.agents_invoked, [QUERY, CONTEXT, RECOMMEND])
        self.assertTrue(t.investigation_id and t.evidence_ids)
        self.assertLess(t.execution_order.index("query"), t.execution_order.index("recommend"))
        self.assertIn(("context", "recommend"), t.transitions)
        consumed = [s for s in t.agent_steps if s["agent"] == RECOMMEND][0]["consumed_evidence_ids"]
        self.assertTrue(set(consumed) & set(t.evidence_ids))

    def test_the_recommendation_agent_asks_for_missing_context_once(self):
        t = summarize(run(WHY))
        self.assertLessEqual(t.execution_order.count("recommend"), 3)
        self.assertLessEqual(t.execution_order.count("context"), 2)
        self.assertLessEqual(t.execution_order.count("query"), 2)
        self.assertTrue({("recommend", "context"), ("recommend", "query")} & set(t.transitions))

    def test_a_simple_query_and_a_document_question_use_one_agent(self):
        self.assertEqual(summarize(run("Show monthly retail sales for D0015")).agents_invoked, [QUERY])
        self.assertEqual(summarize(run("What did AGCO report about tractor demand?")).agents_invoked, [CONTEXT])

    def test_data_and_public_context_run_side_by_side(self):
        r = run("Show retail attainment by dealer and what did AGCO report about tractor demand?")
        t = summarize(r)
        self.assertEqual(sorted(t.agents_invoked), sorted([QUERY, CONTEXT]))
        self.assertTrue(r.results and r.passages and r.validation.passed)


class RoutingTests(unittest.TestCase):
    def test_a_dealer_question_without_a_dealer_asks_which(self):
        r = run("Why is this dealer at risk?")
        self.assertEqual(r.route, "abstain")
        self.assertIn("Which dealer", r.answer)

    def test_next_best_action_for_a_named_dealer_is_an_investigation(self):
        r = run("What should we do next for D0049?")
        self.assertEqual(r.route, "investigation")
        self.assertIsNotNone(r.recommendation)

    def test_a_named_action_is_the_only_one_judged(self):
        r = run("Is ACT-05 feasible for D0049?")
        judged = [t.arguments["action_id"] for t in r.trace if t.tool == "evaluate_action"]
        self.assertEqual(judged, ["ACT-05"])
        self.assertIn("ACT-05", r.answer)

    def test_data_that_is_not_held_is_declined_not_answered_with_something_else(self):
        r = run("What share of our retail sales was financed in 2026?")
        self.assertEqual(r.route, "abstain")

    def test_territories_are_compared_with_service_computed_figures(self):
        r = run("Which territories are furthest behind target?")
        self.assertEqual(r.route, "data")
        rows = r.results["territory_attainment"].rows
        self.assertEqual([x["retail_attainment"] for x in rows], sorted(x["retail_attainment"] for x in rows))

    def test_the_model_classifier_is_used_only_when_no_rule_matches(self):
        advisor = Advisor("sales_performance")
        r = run("Where are we weakest?", advisor=advisor)
        self.assertEqual((r.route, advisor.classified), ("data", ["Where are we weakest?"]))
        advisor = Advisor("sales_performance")
        self.assertEqual(run("Please approve the target change for D0049 now.", advisor=advisor).route, "abstain")
        run(WHY, advisor=advisor)
        self.assertEqual(advisor.classified, [])


class HypothesisEvidenceTests(unittest.TestCase):
    """Trade candidates reach the recommendation answer as hypotheses; they are never offered to a model as fact."""

    def test_a_hypothesis_has_wording_that_says_so(self):
        record = EvidenceRecord(evidence_class="hypothesis", metric="expected_benefit_usd:EU0080012", value=101543.0,
                                unit="USD", scope=SCOPE, source_kind="synthetic", data_build_id="dev", model_id="m")
        self.assertIn("unconfirmed estimate", statement(record))

    def test_hypotheses_are_not_given_to_the_model(self):
        seen = []

        async def gen(question, as_of, passages, failures=None, *, facts=(), **kw):
            seen.extend(facts)
            return Answer(answerable=True, answer="", citations=[]), LlmMeta("fixture", 1.0, 1, 1)
        real = ToolSession.commercial

        async def trades(self, tool, scope, arguments):
            if tool != "find_trade_candidates":
                return await real(self, tool, scope, arguments)
            record = EvidenceRecord(evidence_class="hypothesis", metric="expected_benefit_usd:EU1", value=5.0,
                                    unit="USD", scope=scope, source_kind="synthetic", data_build_id=self.data_build_id,
                                    model_id="m")
            return ToolResult(data_build_id=self.data_build_id, evidence=[record], rows=[{"expected_benefit_usd": 5.0}],
                              columns=[Column(name="expected_benefit_usd", type="number", unit="USD")])

        async def possible(self, action_id, scope):
            decision = await evaluate(self, action_id, scope)
            return {**decision, "checked": True, "feasibility": "conditional"} if action_id == "ACT-01" else decision
        evaluate = ToolSession.evaluate_action
        with mock.patch.object(ToolSession, "commercial", trades), \
                mock.patch.object(ToolSession, "evaluate_action", possible):
            r = run(WHY, generate=gen)
        self.assertIn("find_trade_candidates", r.results)
        self.assertTrue(seen)
        self.assertFalse([f for f in seen if "unconfirmed estimate" in f])


class ModelAndBudgetTests(unittest.TestCase):
    def generator(self, seen):
        async def gen(question, as_of, passages, failures=None, **kw):
            seen.append(kw.get("model"))
            return Answer(answerable=True, answer="", citations=[]), LlmMeta(kw.get("model"), 1.0, 10, 2)
        return gen

    def test_each_agent_has_its_own_model_setting(self):
        seen = []
        with mock.patch.dict(os.environ, {"AGRIINTEL_MODEL_RECOMMENDATION": "gemini-3.8-flash",
                                          "AGRIINTEL_MODEL_CONTEXT": "gemini-3.6-flash"}):
            run(WHY, generate=self.generator(seen))
            run("What did AGCO report about tractor demand?", generate=self.generator(seen))
        self.assertEqual((seen[0], seen[-1]), ("gemini-3.8-flash", "gemini-3.6-flash"))

    def test_tables_and_feasibility_are_written_from_rows_without_a_model(self):
        for question in ("Show monthly retail sales for D0015", "Is ACT-05 feasible for D0049?"):
            seen = []
            r = run(question, generate=self.generator(seen))
            self.assertEqual((seen, r.route != "abstain", r.validation.passed), ([], True, True), question)

    def test_a_model_that_gives_up_on_rows_that_exist_does_not_hide_them(self):
        async def gives_up(*a, **k):
            return Answer(answerable=False, answer="", citations=[]), LlmMeta("fixture", 1.0, 1, 1)
        r = run("Which dealers are below target?", generate=gives_up)
        self.assertEqual((r.route, r.mode), ("data", "deterministic_fallback"))
        self.assertIn("attainment", r.answer)

    def test_a_spent_token_budget_stops_model_calls(self):
        seen = []
        with mock.patch.dict(os.environ, {"AGRIINTEL_TOKEN_BUDGET": "0"}):
            r = run(WHY, generate=self.generator(seen))
        self.assertEqual((seen, r.mode), ([], "deterministic_fallback"))

    def test_the_relevance_screen_can_only_remove_passages(self):
        r = run(WHY, advisor=Advisor())
        self.assertEqual(len(r.passages), 1)
        self.assertEqual(summarize(r).models["context_research"], "fixture-screen")

    def test_a_cancelled_caller_gets_a_bounded_result(self):
        cancel = threading.Event()
        cancel.set()
        r = run(WHY, cancel=cancel)
        self.assertEqual(r.route, "abstain")
        self.assertIn("cancelled", r.answer)


@unittest.skipUnless(os.environ.get("AGRIINTEL_V2_ROOT"), "needs the reviewed v2 runtime and its private root")
class ReviewedDataTests(unittest.TestCase):
    """Runs in a subprocess so the v2 runtime and its data root do not leak into the other tests."""

    def test_every_chart_of_every_journey_draws_and_both_requests_are_served(self):
        env = {**os.environ, "AGRIINTEL_RUNTIME": os.environ["AGRIINTEL_V2_RUNTIME"],
               "AGRIINTEL_DATA_ROOT": os.environ["AGRIINTEL_V2_ROOT"], "GEMINI_API_KEY": ""}
        done = subprocess.run([sys.executable, "-c", V2_CHECK], env=env, capture_output=True, text=True, timeout=400)
        self.assertEqual(done.returncode, 0, done.stderr[-2000:])


V2_CHECK = """
from datetime import date
from agents.trace import summarize
from agents.workflow import investigate
from contracts.models import Scope
from evaluation.demo_journeys import JOURNEYS
from ui.charts import render
kinds = set()
for name, question in JOURNEYS:
    r = investigate(question, Scope(as_of_date=date(2026, 10, 31)))
    assert r.validation.passed, (name, r.validation.failures)
    for spec in r.chart_specs:
        render(spec, r.results[spec.result_ref], total=(r.results["predict_dealer_risk"].rows[0]["projected_shortfall_usd"]
                if spec.chart_type == "waterfall" else None))
        kinds.add(spec.chart_type)
    if name == "dealer_risk":
        order = summarize(r).execution_order
        assert (order.count("query"), order.count("context")) == (2, 2), order
assert {"bar", "line", "shap", "waterfall"} <= kinds, kinds
"""


class PresentationTests(unittest.TestCase):
    def test_an_investigation_reads_as_a_brief_and_its_charts_draw(self):
        r = run(WHY)
        for heading in ("Executive finding", "Figures", "Recommended action", "Approvals", "Limitations"):
            self.assertIn(heading, r.answer)
        types = {c.chart_type for c in r.chart_specs}
        self.assertLessEqual({"shap", "bar"} - types, {"shap"})  # no model for the dev snapshot means no shap
        for spec in r.chart_specs:
            render(spec, r.results[spec.result_ref], total=(r.results["predict_dealer_risk"].rows[0]["projected_shortfall_usd"]
                if spec.chart_type == "waterfall" else None))
