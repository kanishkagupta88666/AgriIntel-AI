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

    def test_metric_question_abstains_without_inventing_numbers(self):
        r = self.run_no_key("Which dealers are likely to miss their sales targets?")
        self.assertEqual(r.route, "abstain")
        self.assertEqual(r.evidence, [])
        self.assertNotIn("search_knowledge", [t.tool for t in r.trace])
        self.assertIn("not part of this build", r.answer)


class FixtureLlmTests(unittest.TestCase):
    """Graph logic with an invented generator (fixture_*). These do not count as live AI results."""

    @staticmethod
    def fixture_generator(replies):
        calls = []

        async def gen(question, as_of, passages, failures=None):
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

    def test_persistent_failure_stops_after_two_retries_and_falls_back(self):
        bad = Answer(answerable=True, answer="Net sales were $9.9 billion.", citations=["agco_er_2026q3#0000"])
        gen = self.fixture_generator([bad])
        r = investigate(self.Q, SCOPE, generate=gen)
        self.assertEqual(len(gen.calls), 3)  # first attempt + 2 retries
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
