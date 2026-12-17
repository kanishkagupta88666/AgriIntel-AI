"""Exercise the real subprocess twice using different clients. Only signal a child of this process."""
import asyncio
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
from time import perf_counter

from mcp import ClientSession, StdioServerParameters, stdio_client

from mcp_server.client import Connection

ROOT = Path.cwd()
BASE = {"as_of_date": "2026-10-31"}
DEALER = {**BASE, "dealer_id": "D0015"}
PROBES = {
    "get_dealer_performance": {"scope": DEALER},
    "get_sales_metrics": {"scope": {**DEALER, "period_start": "2026-08-01", "period_end": "2026-10-31"}},
    "get_inventory_health": {"scope": DEALER},
    "rank_risks": {"scope": BASE, "limit": 5},
    "predict_dealer_risk": {"scope": DEALER},
    "explain_prediction": {"prediction_id": "pred_583adfe03dcf1b14"},
    "evaluate_action": {"scope": DEALER, "action_id": "ACT-10"},
    "search_knowledge": {"knowledge_as_of": "2026-10-31", "query": "USDA 2026 farm income forecast"},
}


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


async def external():
    env = {k: os.environ[k] for k in ("PATH", "HOME", "AGRIINTEL_RUNTIME", "AGRIINTEL_DATA_ROOT")}
    env.update(PYTHONPATH=str(ROOT), HF_HUB_OFFLINE="1")
    config = StdioServerParameters(command=sys.executable, args=["-m", "mcp_server.server"], env=env)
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


async def internal():
    connection = Connection()
    try:
        names = await connection.list_tools()
        output = {}
        for name, args in PROBES.items():
            output[name], _ = await connection.call_tool(name, args)
        # Freeze our own server so requests really are in flight when it dies.
        children = subprocess.check_output(
            ["pgrep", "-P", str(os.getpid()), "-f", "mcp_server/server.py"], text=True
        ).split()
        assert len(children) == 1
        child = int(children[0])
        os.kill(child, signal.SIGSTOP)
        start = perf_counter()
        jobs = list(PROBES)[:6]
        try:
            tasks = [asyncio.create_task(connection.call_tool(name, PROBES[name])) for name in jobs]
            await asyncio.sleep(0.2)
            pending = sum(not task.done() for task in tasks)
        finally:
            os.kill(child, signal.SIGKILL)
        results = await asyncio.gather(*tasks, return_exceptions=True)
        recovery = {
            "pending_before_kill": pending,
            "elapsed_ms": round((perf_counter() - start) * 1000),
            "starts": connection.starts,
            "recovery": {name: type(r).__name__ if isinstance(r, Exception)
                         else {"same": r[0] == output[name], "retried": r[1]}
                         for name, r in zip(jobs, results)},
        }
        out, _ = await connection.call_tool("get_dealer_performance", PROBES["get_dealer_performance"])
        recovery["follow_up"] = out == output["get_dealer_performance"]
        return names, output, recovery
    finally:
        await connection.close()


async def run():
    protocol, ext_names, ext = await external()
    names, output, recovery = await internal()
    Path("logs/protocol.json").write_text(json.dumps({"internal": output, "external": ext}))
    report = {"protocol": protocol, "tools": names, "same_discovery": names == ext_names,
              "identical_payloads": {k: output[k] == ext[k] for k in PROBES},
              "internal_sha256": {k: digest(v) for k, v in output.items()}, **recovery}
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    asyncio.run(run())
