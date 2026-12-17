"""The MCP server on the reviewed v2 runtime: identity is enforced and results equal direct service calls.

Needs AGRIINTEL_V2_RUNTIME (reviewed checkout) and AGRIINTEL_V2_ROOT (built by mcp_server.v2_root); skipped otherwise.
"""
import asyncio
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from mcp_server.client import ROOT, Connection

RUNTIME, V2_ROOT = os.environ.get("AGRIINTEL_V2_RUNTIME"), os.environ.get("AGRIINTEL_V2_ROOT")
BUILD = "syn-interview-s42-v2.0-3a0ed2a85d"
SCOPE = {"as_of_date": "2026-10-31"}
DIRECT = """
import json, sys
sys.path.insert(0, sys.argv[1])
from contracts.models import Scope
from services import predictions
print(predictions.rank_risks(Scope(as_of_date="2026-10-31"), 5).model_dump_json())
"""


@unittest.skipUnless(RUNTIME and V2_ROOT, "set AGRIINTEL_V2_RUNTIME and AGRIINTEL_V2_ROOT")
class V2RuntimeTests(unittest.TestCase):
    def call(self, env, tool, args):
        async def run():
            conn = Connection(timeout_s=120)
            try:
                return (await conn.call_tool(tool, args))[0]
            finally:
                await conn.close()
        with mock.patch.dict(os.environ, env):
            return asyncio.run(run())

    def test_mcp_ranking_equals_the_reviewed_service(self):
        out = self.call({"AGRIINTEL_RUNTIME": RUNTIME, "AGRIINTEL_DATA_ROOT": V2_ROOT},
                        "rank_risks", {"scope": SCOPE, "limit": 5})
        direct = json.loads(subprocess.check_output(
            [sys.executable, "-I", "-c", DIRECT, RUNTIME], text=True,
            env={**os.environ, "AGRIINTEL_DATA_ROOT": V2_ROOT}))
        self.assertEqual(out["data_build_id"], BUILD)
        for key in ("rows", "evidence", "warnings", "columns"):
            self.assertEqual(out[key], direct[key], key)

    def test_a_checkout_that_is_not_the_reviewed_commit_is_refused(self):
        with self.assertRaises(Exception):
            self.call({"AGRIINTEL_RUNTIME": str(Path(ROOT)), "AGRIINTEL_DATA_ROOT": V2_ROOT},
                      "rank_risks", {"scope": SCOPE})


if __name__ == "__main__":
    unittest.main()
