"""Starts the MCP server as a separate process and talks to it over stdio (real index, real BGE)."""
import asyncio
import os
import unittest
from datetime import date

from mcp_server.client import ToolSession
from rag.corpus import load_documents
from rag.index import BgeEmbedder, build_index, publish_current
from rag.search import KnowledgeIndex


class ServerProcessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.emb = BgeEmbedder()
        publish_current(build_index(load_documents(), cls.emb))

    def test_lists_exactly_the_registered_tools_and_calls_one(self):
        async def run():
            async with ToolSession() as s:
                tools = await s.list_tools()
                index_id, passages = await s.search_knowledge("AGCO third quarter 2026 net sales", date(2026, 10, 31))
                return tools, index_id, passages, s.trace, s.startup_ms
        tools, index_id, passages, trace, startup = asyncio.run(run())
        # The commercial tools are registered always; without the reviewed runtime they refuse when called.
        self.assertEqual(tools, ["compare_dealers", "evaluate_action", "explain_prediction",
                                 "find_growth_opportunities", "find_trade_candidates", "forecast_demand",
                                 "get_action_outcomes", "get_dealer_performance", "get_inventory_health",
                                 "get_sales_metrics", "predict_dealer_risk", "query_metrics", "rank_risks",
                                 "search_knowledge", "simulate_scenario"])
        self.assertEqual(len(passages), 5)
        self.assertEqual(trace[0].tool, "search_knowledge")
        self.assertIsNone(trace[0].error)
        self.assertGreater(trace[0].duration_ms, 0)
        self.assertGreater(startup, 0)

    def test_result_through_the_protocol_equals_a_direct_call(self):
        direct = KnowledgeIndex.load(self._dir(), self.emb).search("farm income forecast", date(2026, 10, 31), k=5)

        async def run():
            async with ToolSession() as s:
                return (await s.search_knowledge("farm income forecast", date(2026, 10, 31)))[1]
        via_mcp = asyncio.run(run())
        self.assertEqual([p.chunk_id for p in via_mcp], [p.chunk_id for p in direct])
        self.assertEqual([p.text for p in via_mcp], [p.text for p in direct])

    def test_later_dated_documents_are_filtered_in_the_server_process(self):
        async def run():
            async with ToolSession() as s:
                return (await s.search_knowledge("WASDE corn production November", date(2026, 10, 31), k=10))[1]
        self.assertNotIn("usda_wasde_2026_11", {p.doc_id for p in asyncio.run(run())})

    def test_secrets_are_not_passed_to_the_server_environment(self):
        from mcp_server.client import _server_env
        os.environ["GEMINI_API_KEY"] = "fixture_not_a_real_key"
        try:
            self.assertNotIn("GEMINI_API_KEY", _server_env())
        finally:
            del os.environ["GEMINI_API_KEY"]

    @staticmethod
    def _dir():
        from rag.index import current_index_dir
        return current_index_dir()
