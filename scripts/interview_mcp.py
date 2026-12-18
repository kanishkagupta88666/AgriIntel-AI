"""Local independent MCP SDK discovery and read-only calls."""

import asyncio
import hashlib
import json
import os
from pathlib import Path
import sys

from mcp import ClientSession, StdioServerParameters, stdio_client


ROOT = Path.cwd()
BASE = {"as_of_date": "2026-10-31"}
DEALER = {**BASE, "dealer_id": "D0015"}
PROBES = {
    "get_dealer_performance": {"scope": DEALER},
    "get_sales_metrics": {
        "scope": {**DEALER, "period_start": "2026-08-01", "period_end": "2026-10-31"}
    },
    "get_inventory_health": {"scope": DEALER},
    "rank_risks": {"scope": BASE, "limit": 5},
    "predict_dealer_risk": {"scope": DEALER},
    "explain_prediction": {"prediction_id": "pred_583adfe03dcf1b14"},
    "evaluate_action": {"scope": DEALER, "action_id": "ACT-10"},
    "search_knowledge": {
        "knowledge_as_of": "2026-10-31",
        "query": "USDA 2026 farm income forecast",
    },
}


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


async def external():
    env = {
        k: os.environ[k]
        for k in ("PATH", "HOME", "AGRIINTEL_RUNTIME", "AGRIINTEL_DATA_ROOT")
    }
    env.update(PYTHONPATH=str(ROOT), HF_HUB_OFFLINE="1")
    config = StdioServerParameters(
        command=sys.executable, args=["-m", "mcp_server.server"], env=env
    )
    results = {}
    async with stdio_client(config) as (read, write):
        async with ClientSession(read, write) as session:
            initialized = await session.initialize()
            names = sorted(t.name for t in (await session.list_tools()).tools)
            for name, args in PROBES.items():
                result = await session.call_tool(name, args)
                assert not result.is_error and result.structured_content
                results[name] = result.structured_content
    return initialized.protocol_version, names, results


if __name__ == "__main__":
    protocol, names, results = asyncio.run(external())
    assert len(names) == 15 and set(PROBES) <= set(names)
    print(protocol, names)
    print("Successful read digests", {k: digest(v) for k, v in results.items()})
