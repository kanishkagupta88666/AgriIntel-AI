import os
import unittest
from datetime import date
from unittest import mock

from agents.llm import Answer, LlmMeta
from agents.validator import validate_knowledge_answer
from agents.workflow import investigate
from contracts.models import RetrievedPassage, Scope

SCOPE = Scope(as_of_date=date(2026, 10, 31))


def _p(chunk, text):
    return RetrievedPassage(doc_id=chunk.split("#")[0], chunk_id=chunk, title="t", publisher="p", url="u",
                            text=text, score=1.0)


class ValidatorTests(unittest.TestCase):
    P = [_p("d#0000", "Net sales were $2,300.5 million, down 8.6% from last year.")]

    def test_valid_answer_passes(self):
        self.assertTrue(validate_knowledge_answer("Sales fell 8.6% to $2,300.5 million.", ["d#0000"], self.P).passed)

    def test_number_not_in_cited_passage_fails(self):
        v = validate_knowledge_answer("Sales fell 9.1%.", ["d#0000"], self.P)
        self.assertFalse(v.passed)
        self.assertIn("9.1", v.failures[0])

    def test_unknown_or_missing_citation_fails(self):
        self.assertFalse(validate_knowledge_answer("Sales fell 8.6%.", ["zzz#0001"], self.P).passed)
        self.assertFalse(validate_knowledge_answer("Sales fell 8.6%.", [], self.P).passed)

    def test_number_from_the_question_is_allowed(self):
        self.assertTrue(validate_knowledge_answer("Net sales in 2026 fell 8.6%.", ["d#0000"], self.P,
                                                  question="What happened in 2026?").passed)

    def test_partial_number_match_is_not_accepted(self):
        self.assertFalse(validate_knowledge_answer("Sales were 300.5 million.", ["d#0000"], self.P).passed)


class NoKeyTests(unittest.TestCase):
    """No API key: the knowledge route runs through the real MCP server and is labelled as a fallback."""

    def run_no_key(self, question):
        with mock.patch("agents.workflow.llm_available", return_value=False):
            return investigate(question, SCOPE)

    def test_knowledge_route_is_labelled_deterministic_fallback_and_cites_real_chunks(self):
        r = self.run_no_key("What were AGCO's net sales in the third quarter of 2026?")
        self.assertEqual((r.route, r.mode), ("knowledge", "deterministic_fallback"))
        self.assertIn("deterministic_fallback", r.answer)
        self.assertTrue(r.evidence and r.passages)
        stored = {p.chunk_id for p in r.passages}
        self.assertTrue(all(e.chunk_id in stored and e.source_kind == "public" for e in r.evidence))
        tools = [t.tool for t in r.trace]
        self.assertIn("search_knowledge", tools)
        self.assertNotIn("gemini.generate", tools)
        self.assertTrue(all(p.published_on is None or p.published_on <= SCOPE.as_of_date for p in r.passages))

    def test_data_route_calls_the_real_metric_tool_and_labels_the_fallback(self):
        r = self.run_no_key("Which dealers have the lowest sales attainment?")
        self.assertEqual((r.route, r.mode), ("data", "deterministic_fallback"))
        tools = [t.tool for t in r.trace]
        self.assertIn("get_dealer_performance", tools)
        self.assertNotIn("search_knowledge", tools)               # a data-only question does not need RAG
        self.assertNotIn("evaluate_action", tools)
        self.assertIsNone(r.recommendation)
        res = r.results["get_dealer_performance"]
        self.assertTrue(r.evidence and all(e.data_build_id == res.data_build_id for e in r.evidence))
        self.assertEqual(len(r.chart_specs), 1)
        self.assertIn(res.data_build_id, r.answer)

    def test_investigation_route_uses_all_three_agents_and_ends_in_a_playbook_recommendation(self):
        r = self.run_no_key("Why is D0049 missing its target and what should we do?")
        self.assertEqual(r.route, "investigation")
        tools = [t.tool for t in r.trace]
        for needed in ("get_dealer_performance", "search_knowledge", "evaluate_action"):
            self.assertIn(needed, tools)
        self.assertEqual(tools.count("evaluate_action"), 10)      # the whole ten-action playbook is compared
        self.assertEqual(r.recommendation.subject_ids, ["D0049"])
        self.assertIn(r.recommendation.action_id, ("ACT-03", "ACT-10"))
        from services import metrics
        dealer = SCOPE.model_copy(update={"dealer_id": "D0049"})
        known = {e.evidence_id for res in (metrics.get_dealer_performance(dealer), metrics.predict_dealer_risk(dealer))
                 for e in res.evidence if e.scope.dealer_id == "D0049"}
        self.assertTrue(r.recommendation.evidence_ids)
        self.assertTrue(set(r.recommendation.evidence_ids) <= known)  # every cited ID is a real service evidence ID
        self.assertNotEqual(r.recommendation.feasibility, "infeasible")

    def test_unknown_dealer_is_an_error_not_a_made_up_answer(self):
        # P0.4 remediation: a nonexistent entity now gets a specific, bounded refusal instead of an exception.
        r = self.run_no_key("Why is D9999 missing its target?")
        self.assertEqual((r.route, r.validation.passed), ("abstain", False))
        self.assertIn("D9999", r.answer)
        self.assertEqual((r.results, r.evidence, r.recommendation), ({}, [], None))


class FixtureLlmTests(unittest.TestCase):
    """Graph logic with an invented generator (fixture_*). These do not count as live AI results."""

    @staticmethod
    def fixture_generator(replies):
        calls = []

        async def gen(question, as_of, passages, failures=None, **kw):
            calls.append(failures)
            a = replies[min(len(calls) - 1, len(replies) - 1)]
            a = a(passages) if callable(a) else a
            return a, LlmMeta("fixture", 1.0, 1, 1)
        gen.calls = calls
        return gen

    Q = "What were AGCO's net sales in the third quarter of 2026?"

    def test_valid_answer_passes_first_time(self):
        gen = self.fixture_generator([lambda ps: Answer(answerable=True, answer="Net sales were $2.3 billion.",
                                                        citations=[next(p.chunk_id for p in ps if "$2.3 billion" in p.text)])])
        r = investigate(self.Q, SCOPE, generate=gen)
        self.assertEqual((r.route, r.mode), ("knowledge", "llm"))
        self.assertEqual(len(gen.calls), 1)

    def test_invalid_answer_is_retried_with_failures_then_fixed(self):
        good = lambda ps: Answer(answerable=True, answer="Net sales were $2.3 billion.",
                                 citations=[next(p.chunk_id for p in ps if "$2.3 billion" in p.text)])
        bad = Answer(answerable=True, answer="Net sales were $9.9 billion.", citations=["agco_er_2026q3#0000"])
        gen = self.fixture_generator([bad, good])
        r = investigate(self.Q, SCOPE, generate=gen)
        self.assertEqual(r.mode, "llm")
        self.assertEqual(len(gen.calls), 2)
        self.assertIsNone(gen.calls[0])
        self.assertTrue(any("9.9" in f for f in gen.calls[1]))

    def test_persistent_failure_stops_after_one_retry_and_falls_back(self):
        bad = Answer(answerable=True, answer="Net sales were $9.9 billion.", citations=["agco_er_2026q3#0000"])
        gen = self.fixture_generator([bad])
        r = investigate(self.Q, SCOPE, generate=gen)
        self.assertEqual(len(gen.calls), 2)  # first attempt + one bounded retry
        self.assertEqual(r.mode, "deterministic_fallback")
        self.assertIn("failed evidence validation", r.answer)
        self.assertNotIn("9.9", r.answer)

    def test_model_abstention_gives_abstain_route(self):
        gen = self.fixture_generator([Answer(answerable=False, answer="", citations=[])])
        r = investigate("What was John Deere's revenue in 2026?", SCOPE, generate=gen)
        self.assertEqual(r.route, "abstain")
        self.assertEqual(r.evidence, [])

    def test_api_failure_falls_back_and_records_the_error(self):
        async def broken(*a, **k):
            raise RuntimeError("Gemini call failed: code=503 status=UNAVAILABLE")
        r = investigate(self.Q, SCOPE, generate=broken)
        self.assertEqual(r.mode, "deterministic_fallback")
        self.assertTrue(any(t.tool == "gemini.generate" and t.error for t in r.trace))


class EvidenceValidatorTests(unittest.TestCase):
    """Numbers traced to evidence values, with scaling and rounding (invented fixture_* evidence)."""

    @staticmethod
    def fixture_evidence(metric, value, unit):
        from contracts.models import EvidenceRecord
        return EvidenceRecord(evidence_class="observation", metric=metric, value=value, unit=unit,
                              scope=SCOPE.model_copy(update={"dealer_id": "fixture_d1"}), source_kind="synthetic",
                              data_build_id="fixture_build")

    def check(self, answer, *evs, question=""):
        from agents.validator import validate_answer
        return validate_answer(answer, [e.evidence_id for e in evs], [], list(evs), question)

    def test_percent_and_scaled_money_formats_are_supported(self):
        att = self.fixture_evidence("retail_attainment", 0.2787, "ratio")
        rev = self.fixture_evidence("retail_revenue_usd", 564594.94, "USD")
        self.assertTrue(self.check("Attainment was 27.9% on $564,595 of revenue ($0.56 million, or $564.6K).", att, rev).passed)

    def test_unsupported_number_and_uncited_evidence_fail(self):
        att = self.fixture_evidence("retail_attainment", 0.2787, "ratio")
        rev = self.fixture_evidence("retail_revenue_usd", 564594.94, "USD")
        self.assertFalse(self.check("Attainment was 31.0%.", att).passed)
        self.assertFalse(self.check("Revenue was $564,595.", att).passed)   # revenue evidence not cited
        self.assertTrue(self.check("Revenue was $564,595.", att, rev).passed)

    def test_dealer_ids_and_evidence_ids_are_not_treated_as_numbers(self):
        att = self.fixture_evidence("retail_attainment", 0.2787, "ratio")
        self.assertTrue(self.check(f"D0049 and D0037 are low; attainment 27.9% ({att.evidence_id}).", att).passed)

    def test_unknown_citation_fails(self):
        from agents.validator import validate_answer
        self.assertFalse(validate_answer("Fine.", ["ev_deadbeefdeadbeef"], [], []).passed)

    def test_dates_and_years_are_not_checked(self):
        att = self.fixture_evidence("retail_attainment", 0.2787, "ratio")
        self.assertTrue(self.check("Between 2026-08-01 and 2026-10-31 attainment was 27.9%.", att).passed)
