"""Commercial questions that used to fall through to documents or to a needless question. Routing only, no data."""
import unittest
from datetime import date

from agents.router import company_wide, parse

AS_OF = date(2026, 10, 31)


class Routes(unittest.TestCase):
    def test_stock_attention_reads_stock_not_filings(self):
        for q in ("Which inventory needs management attention?", "Which ageing stock needs attention?",
                  "Show ageing inventory by dealer"):
            i = parse(q, AS_OF)
            self.assertEqual((i.route, i.inventory), ("data", True), q)
        self.assertEqual(parse("What did Deere report about inventory?", AS_OF).route, "knowledge")

    def test_allocation_reads_the_reviewed_allocation_service(self):
        for q in ("Which dealers are short of allocation?", "Review the wholesale allocation for T02"):
            i = parse(q, AS_OF)
            self.assertEqual((i.route, i.tool, dict(i.arguments)["metric"]), ("data", "query_metrics", "allocation_review"), q)

    def test_a_feasibility_question_without_a_dealer_has_a_company_wide_list(self):
        for q, tool in (("Are there feasible dealer trade opportunities?", "find_trade_candidates"),
                        ("Which inactive customers can we win back?", "find_growth_opportunities")):
            self.assertTrue(parse(q, AS_OF).needs_dealer, q)
            self.assertEqual(company_wide(q).tool, tool, q)
        self.assertIsNone(company_wide("Is ACT-05 feasible for this dealer?"))


if __name__ == "__main__":
    unittest.main()
