"""R-19 regressions: restart amplification, stale connection, timeouts, bounded retries, result caps."""
import asyncio
import os
import signal
import subprocess
import unittest
from datetime import date

from fastmcp.exceptions import ToolError

from mcp_server.client import Connection, ToolTimeout, TransportError
from rag.corpus import load_documents
from rag.index import BgeEmbedder, build_index, publish_current

SEARCH = {"query": "AGCO net sales", "knowledge_as_of": "2026-10-31"}


class FakeClient:
    """Stands in for one server process. `behaviour` is "ok", "dead" or "hang"."""

    def __init__(self, behaviour):
        self.behaviour, self.closed, self.calls = behaviour, False, 0

    def is_connected(self):
        return not self.closed  # like the real client: stays True when the process dies

    async def __aexit__(self, *exc):
        self.closed = True

    async def call_tool(self, tool, arguments):
        self.calls += 1
        await asyncio.sleep(0.01)
        if self.behaviour == "hang":
            await asyncio.sleep(60)
        if self.behaviour == "dead" or self.closed:
            raise ConnectionError("Connection closed")
        return type("R", (), {"structured_content": {"ok": True}})()


def fake_connection(behaviours, **kwargs):
    """A Connection whose n-th start yields behaviours[n] (the last one repeats)."""
    conn = Connection(**kwargs)
    conn.clients = []

    async def start():
        client = FakeClient(behaviours[min(conn.starts, len(behaviours) - 1)])
        conn.clients.append(client)
        conn._client, conn.starts = client, conn.starts + 1
    conn._start = start
    return conn


class ReconnectTests(unittest.TestCase):
    def test_concurrent_callers_of_a_dead_server_restart_it_once_and_all_succeed(self):
        async def run():
            conn = fake_connection(["dead", "ok"])
            results = await asyncio.gather(*[conn.call_tool("t", {}) for _ in range(8)])
            return conn, results
        conn, results = asyncio.run(run())
        self.assertEqual([r[0] for r in results], [{"ok": True}] * 8)
        self.assertEqual(conn.starts, 2)

    def test_a_server_that_keeps_dying_fails_visibly_after_one_retry(self):
        async def run():
            conn = fake_connection(["dead"])
            with self.assertRaises(TransportError):
                await conn.call_tool("t", {})
            return conn
        conn = asyncio.run(run())
        self.assertEqual(sum(c.calls for c in conn.clients), 2)

    def test_a_hung_call_times_out_is_not_retried_and_the_server_is_replaced(self):
        async def run():
            conn = fake_connection(["hang", "ok"], timeout_s=0.05)
            with self.assertRaises(ToolTimeout):
                await conn.call_tool("t", {})
            self.assertEqual(sum(c.calls for c in conn.clients), 1)
            return (await conn.call_tool("t", {}))[0]
        self.assertEqual(asyncio.run(run()), {"ok": True})


class RealServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        publish_current(build_index(load_documents(), BgeEmbedder()))

    def test_killing_the_server_during_concurrent_calls_recovers_with_one_restart(self):
        async def run():
            conn = Connection()
            try:
                await conn.call_tool("search_knowledge", SEARCH)
                for pid in subprocess.run(["pgrep", "-P", str(os.getpid()), "-f", "mcp_server/server.py"],
                                          capture_output=True, text=True).stdout.split():
                    os.kill(int(pid), signal.SIGKILL)
                await asyncio.sleep(0.3)
                results = await asyncio.gather(*[conn.call_tool("search_knowledge", SEARCH) for _ in range(6)])
                return conn.starts, results
            finally:
                await conn.close()
        starts, results = asyncio.run(run())
        self.assertEqual(starts, 2)
        self.assertTrue(all(len(r["passages"]) == 5 for r, _ in results))

    def test_oversized_and_invalid_requests_are_refused_not_truncated(self):
        async def run():
            conn = Connection()
            errors = []
            try:
                for tool, args in (("search_knowledge", {**SEARCH, "k": 1000}),
                                   ("search_knowledge", {**SEARCH, "k": 0}),
                                   ("search_knowledge", {**SEARCH, "query": "x" * 2001}),
                                   ("rank_risks", {"scope": {"as_of_date": date(2026, 10, 31).isoformat()},
                                                   "limit": 100000})):
                    try:
                        await conn.call_tool(tool, args)
                    except ToolError:
                        errors.append(tool)
                return errors, conn.starts
            finally:
                await conn.close()
        errors, starts = asyncio.run(run())
        self.assertEqual(len(errors), 4)
        self.assertEqual(starts, 1)


if __name__ == "__main__":
    unittest.main()
