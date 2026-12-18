"""Connection lifecycle of the shared MCP service: reuse, cleanup, reconnection, concurrency, errors."""
import asyncio
import os
import signal
import subprocess
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from unittest import mock

from fastmcp.exceptions import ToolError

from agents.workflow import investigate
from contracts.models import Scope
from mcp_server.client import ToolSession, get_service, shutdown_service
from rag.corpus import load_documents
from rag.index import BgeEmbedder, build_index, publish_current

SCOPE = Scope(as_of_date=date(2026, 10, 31))


def server_children() -> list[int]:
    out = subprocess.run(["pgrep", "-P", str(os.getpid()), "-f", "mcp_server/server.py"],
                         capture_output=True, text=True).stdout.split()
    return [int(p) for p in out]


class LifecycleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        publish_current(build_index(load_documents(), BgeEmbedder()))

    def setUp(self):
        shutdown_service()

    def tearDown(self):
        shutdown_service()

    def investigate_no_key(self, q="What net farm income did USDA forecast for 2026?"):
        with mock.patch("agents.workflow.llm_available", return_value=False):
            return investigate(q, SCOPE)

    def test_server_is_started_once_and_reused_across_investigations(self):
        first = self.investigate_no_key()
        second = self.investigate_no_key("How did the Farm Capital Investment Index move?")
        self.assertIn("mcp.start_server", [t.tool for t in first.trace])
        self.assertNotIn("mcp.start_server", [t.tool for t in second.trace])
        self.assertEqual(get_service().connection.starts, 1)
        self.assertEqual(len(server_children()), 1)

    def test_shutdown_leaves_no_server_process(self):
        self.investigate_no_key()
        self.assertEqual(len(server_children()), 1)
        shutdown_service()
        time.sleep(0.5)
        self.assertEqual(server_children(), [])

    def test_killed_server_is_restarted_and_the_call_succeeds(self):
        self.investigate_no_key()
        (pid,) = server_children()
        os.kill(pid, signal.SIGKILL)
        time.sleep(0.5)
        r = self.investigate_no_key("What was the Ag Economy Barometer reading in August?")
        self.assertEqual(r.route, "knowledge")
        self.assertIn("mcp.reconnect", [t.tool for t in r.trace])
        self.assertEqual(get_service().connection.starts, 2)
        self.assertEqual(len(server_children()), 1)

    def test_concurrent_requests_on_one_connection_all_succeed_with_one_index(self):
        async def many(conn):
            async def one(i):
                async with ToolSession(conn) as s:
                    return await s.search_knowledge(f"farm income forecast {i}", date(2026, 10, 31))
            return await asyncio.gather(*(one(i) for i in range(12)))
        results = get_service().run(many)
        self.assertEqual(len({index_id for index_id, _ in results}), 1)  # one index for every request
        self.assertTrue(all(len(p) == 5 for _, p in results))
        self.assertEqual(get_service().connection.starts, 1)

    def test_concurrent_investigations_from_threads(self):
        with ThreadPoolExecutor(4) as ex:
            rs = list(ex.map(lambda i: self.investigate_no_key(f"What net farm income did USDA forecast? ({i})"),
                             range(4)))
        self.assertTrue(all(r.route == "knowledge" for r in rs))
        self.assertEqual(get_service().connection.starts, 1)

    def test_tool_error_is_raised_recorded_and_not_retried_and_connection_survives(self):
        async def bad(conn):
            async with ToolSession(conn) as s:
                try:
                    await s.search_knowledge("x", date(2026, 10, 31), k=0)
                except ToolError as e:
                    return s.trace, str(e)[:80]
        trace, _ = get_service().run(bad)
        self.assertIsNotNone(trace[-1].error)
        self.assertNotIn("mcp.reconnect", [t.tool for t in trace])
        self.assertEqual(get_service().connection.starts, 1)
        self.assertEqual(self.investigate_no_key().route, "knowledge")
