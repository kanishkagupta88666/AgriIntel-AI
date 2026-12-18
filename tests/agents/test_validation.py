"""R-17 regressions and the slice's structural checks (dates, units, labels, charts, leakage, build)."""
import unittest
from datetime import date

from agents.llm import Answer, LlmMeta
from agents.validator import check_claims, check_structure
from agents.workflow import investigate
from contracts.models import ChartSpec, Column, EvidenceRecord, RetrievedPassage, Scope, ToolResult

SCOPE = Scope(as_of_date=date(2026, 10, 31))
Q = "What were AGCO's net sales in the third quarter of 2026?"
BAD = Answer(answerable=True, answer="Net sales were $9.9 billion.", citations=["agco_er_2026q3#0000"])


def scripted(*steps):
    """Each step is an Answer to return or an exception to raise; the last repeats."""
    calls = []

    async def gen(question, as_of, passages, failures=None, **kw):
        step = steps[min(len(calls), len(steps) - 1)]
        calls.append(failures)
        if isinstance(step, Exception):
            raise step
        return step, LlmMeta("fixture", 1.0, 1, 1)
    gen.calls = calls
    return gen


class FailedValidationTests(unittest.TestCase):
    def assert_refused(self, r):
        self.assertFalse(r.validation.passed)
        self.assertTrue(r.validation.failures)
        self.assertEqual((r.route, r.mode), ("abstain", "deterministic_fallback"))
        self.assertIsNone(r.recommendation)
        self.assertEqual(r.chart_specs, [])
        self.assertNotIn("9.9", r.answer)

    def test_answer_that_never_validates_is_reported_as_failed_and_abstained(self):
        gen = scripted(BAD)
        self.assert_refused(investigate(Q, SCOPE, generate=gen))
        self.assertEqual(len(gen.calls), 2)

    def test_api_error_on_a_retry_does_not_turn_a_failed_validation_into_a_pass(self):
        gen = scripted(BAD, RuntimeError("Gemini call failed: code=503"))
        self.assert_refused(investigate(Q, SCOPE, generate=gen))
        self.assertLessEqual(len(gen.calls), 2)


def evidence(metric, value, unit, cls="observation"):
    return EvidenceRecord(evidence_class=cls, metric=metric, value=value, unit=unit, source_kind="synthetic",
                          scope=SCOPE.model_copy(update={"dealer_id": "fixture_d1", "period_start": date(2026, 8, 1),
                                                         "period_end": date(2026, 10, 31)}),
                          data_build_id="fixture_build", model_id="fixture_m" if cls in ("prediction", "attribution") else None)


class ClaimTests(unittest.TestCase):
    def failures(self, answer, *evs):
        return check_claims(answer, [e.evidence_id for e in evs], [], list(evs), "", SCOPE.as_of_date)

    def test_money_must_match_a_usd_value_and_percent_a_ratio(self):
        att = evidence("retail_attainment", 0.5, "ratio")
        units = evidence("units_on_hand", 50, "units")
        self.assertEqual(self.failures("Attainment was 50%.", att), [])
        self.assertTrue(self.failures("The gap was $50.", units))
        self.assertTrue(self.failures("Attainment was 50%.", units))

    def test_a_negative_attribution_may_be_quoted_by_its_size(self):
        from agents.validator import validate_answer
        drv = evidence("logodds_contribution:x", -2.659814, "log-odds", "attribution")
        self.assertTrue(validate_answer("It lowers the model's risk by 2.66.", [drv.evidence_id], [], [drv]).passed)
        usd = evidence("realized_gap_usd", -40.0, "USD")
        self.assertFalse(validate_answer("The gap is 40.", [usd.evidence_id], [], [usd]).passed)

    def test_dates_must_come_from_the_evidence(self):
        att = evidence("retail_attainment", 0.5, "ratio")
        self.assertEqual(self.failures("From 2026-08-01 to 2026-10-31 attainment was 50%.", att), [])
        self.assertTrue(self.failures("On 2025-03-09 attainment was 50%.", att))
        self.assertTrue(self.failures("In 2019 attainment was 50%.", att))

    def test_a_forecast_must_be_worded_as_one(self):
        p = evidence("projected_shortfall_usd", 100.0, "USD", "prediction")
        self.assertEqual(self.failures("The model projects a $100 shortfall.", p), [])
        self.assertTrue(self.failures("The dealer lost $100.", p))

    def test_a_why_question_needs_a_cited_attribution(self):
        att = evidence("retail_attainment", 0.5, "ratio")
        drv = evidence("logodds_contribution:x", 1.2, "log-odds", "attribution")
        args = ([], [att, drv], "Why is it behind?", SCOPE.as_of_date)
        self.assertTrue(check_claims("Attainment was 50%.", [att.evidence_id], *args))
        self.assertEqual(check_claims("Attainment was 50%. Model attribution: x raises the score by 1.20 log-odds.",
                                      [att.evidence_id, drv.evidence_id], *args), [])


class LabelTests(unittest.TestCase):
    def test_a_generated_answer_over_synthetic_data_carries_the_labels_itself(self):
        async def gen(question, as_of, passages, failures=None, facts=None, **kw):
            fact = next(f for f in facts if f.startswith("[ev_") and "retail_attainment" in f)
            said = fact.split("STATEMENT: ")[1].split(" (metric ")[0]  # copy the canonical wording
            return (Answer(answerable=True, answer=said, citations=[fact.split("]")[0][1:]]),
                    LlmMeta("fixture", 1.0, 1, 1))
        r = investigate("Which dealers have the lowest sales attainment?", SCOPE, generate=gen)
        self.assertEqual(r.mode, "llm")
        self.assertIn("synthetic", r.answer.lower())


class StructureTests(unittest.TestCase):
    RESULT = ToolResult(data_build_id="fixture_build", columns=[Column(name="dealer_id", type="string"),
                        Column(name="v", type="number")], rows=[{"dealer_id": "d", "v": 1.0}])

    def check(self, **kw):
        base = dict(charts=[], results={"r": self.RESULT}, evidence=[], passages=[], as_of=SCOPE.as_of_date)
        return check_structure(**{**base, **kw})

    def test_chart_must_match_a_result_and_its_columns(self):
        ok = ChartSpec(chart_type="bar", title="t", result_ref="r", x="dealer_id", y=["v"])
        self.assertEqual(self.check(charts=[ok]), [])
        self.assertTrue(self.check(charts=[ok.model_copy(update={"result_ref": "missing"})]))
        self.assertTrue(self.check(charts=[ok.model_copy(update={"y": ["nope"]})]))

    def test_late_passage_and_mixed_build_fail(self):
        late = RetrievedPassage(doc_id="d", chunk_id="d#0000", title="t", publisher="p", url="u", text="x",
                                score=1.0, published_on=date(2026, 11, 1))
        self.assertTrue(self.check(passages=[late]))
        self.assertTrue(self.check(evidence=[evidence("m", 1, "USD").model_copy(update={"data_build_id": "other"})]))


if __name__ == "__main__":
    unittest.main()
