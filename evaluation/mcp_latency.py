"""MCP tool latency: python -m evaluation.mcp_latency

Measures, over the real stdio protocol: server start-up (process spawn + BGE and index load), the first
search_knowledge call, and 50 further calls (25 questions x 2 passes), against the same query run directly
in-process. Writes evaluation/results/mcp_latency.json.
"""
import asyncio
import json
import statistics
import time
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np

from mcp_server.client import ToolSession
from rag.index import BgeEmbedder, current_index_dir
from rag.search import KnowledgeIndex

HERE = Path(__file__).parent


def _stats(xs):
    return {"n": len(xs), "median_ms": round(statistics.median(xs), 1),
            "p95_ms": round(float(np.percentile(xs, 95)), 1), "max_ms": round(max(xs), 1)}


async def main() -> dict:
    qs = [q for q in json.loads((HERE / "retrieval_questions.json").read_text())["questions"]]
    as_of = date(2026, 10, 31)
    emb = BgeEmbedder()
    idx = KnowledgeIndex.load(current_index_dir(), emb)
    idx.search("warm up", as_of)
    direct = []
    for q in qs * 2:
        t = time.perf_counter()
        idx.search(q["q"], as_of)
        direct.append((time.perf_counter() - t) * 1000)
    async with ToolSession() as s:
        first, via = None, []
        for i, q in enumerate(qs * 2):
            t = time.perf_counter()
            await s.search_knowledge(q["q"], as_of)
            ms = (time.perf_counter() - t) * 1000
            if i == 0:
                first = ms
            else:
                via.append(ms)
        startup = s.startup_ms
    out = {"measured_on": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "server_startup_ms": round(startup, 0), "first_call_ms": round(first, 1),
           "search_knowledge_via_mcp": _stats(via), "search_direct_in_process": _stats(direct),
           "note": "via-MCP time includes JSON serialisation and stdio; direct time is retriever only"}
    (HERE / "results" / "mcp_latency.json").write_text(json.dumps(out, indent=2))
    return out


if __name__ == "__main__":
    print(json.dumps(asyncio.run(main()), indent=2))
