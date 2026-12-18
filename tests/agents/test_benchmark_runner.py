"""The benchmark runner: both question sets load whole, and only computable measures get a number."""
import unittest

from evaluation.run_benchmark import load_cases, score


class BenchmarkRunnerTests(unittest.TestCase):
    def test_both_question_sets_load_whole(self):
        fifty, matrix = load_cases("50"), load_cases("136")
        self.assertEqual((len(fifty), len(matrix)), (50, 136))
        self.assertEqual(sum(c["must_abstain"] for c in matrix), 16)
        self.assertEqual(len({c["id"] for c in matrix}), 136)
        sal = next(c for c in matrix if c["id"] == "SAL-08")
        self.assertEqual(sal["expected_tools"], ["get_sales_metrics", "forecast_demand"])

    def test_measures_without_reviewed_labels_stay_empty(self):
        cases = [{"id": "A", "must_abstain": True, "expected_tools": []},
                 {"id": "B", "must_abstain": False, "expected_tools": ["compare_dealers"]}]
        rows = [{"id": "A", "abstained": True, "tools": [], "passed": True, "ms": 10, "tokens_in": 0, "tokens_out": 0,
                 "cost_usd": 0.0},
                {"id": "B", "abstained": False, "tools": ["search_knowledge"], "passed": True, "ms": 30,
                 "tokens_in": 10, "tokens_out": 2, "cost_usd": None}]
        out = score(cases, rows)
        self.assertEqual((out["abstention_accuracy"], out["tool_selection_accuracy"], out["median_ms"]), (1.0, 0.0, 20))
        self.assertIsNone(out["estimated_cost_usd"])  # one call has no listed price
        for name in ("answer_correctness", "evidence_support", "citation_correctness", "action_feasibility"):
            self.assertIsNone(out[name])
