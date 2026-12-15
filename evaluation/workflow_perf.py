"""End-to-end workflow timings: GEMINI_MODEL=<id> python -m evaluation.workflow_perf [--no-llm]

Runs 7 questions (2 knowledge, 2 data, 3 investigation, 2 of them using the risk, ranking and explanation tools) x 3 passes through investigate() on the shared MCP
connection, and reports wall time and per-step durations from the real trace. Pass 1 includes server start-up.
Results: evaluation/results/workflow_perf_<model|no_llm>.json. A failed or fallback run is counted, not hidden.
"""
import argparse
import json
import os
import statistics
import time
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path
from unittest import mock

from agents.workflow import investigate
from contracts.models import Scope
from mcp_server.client import shutdown_service

QUESTIONS = ["What net farm income did USDA forecast for 2026?",
             "How did the Farm Capital Investment Index move in October?",
             "Which dealers have the lowest sales attainment?",
             "Which dealers have aged inventory?",
             "Why is D0049 missing its target and what should we do?",
             "Which dealerships are likely to miss their targets, and what should management do?",
             "Why is D0116 at risk of missing its target and what should we do?"]


def main(no_llm: bool, passes: int = 3):
    scope = Scope(as_of_date=date(2026, 10, 31))
    rows = []
    patch = mock.patch("agents.workflow.llm_available", return_value=False) if no_llm else mock.MagicMock()
    with patch:
        for p in range(1, passes + 1):
            for q in QUESTIONS:
                t = time.perf_counter()
                try:
                    r = investigate(q, scope)
                    rec = {"pass": p, "q": q, "route": r.route, "mode": r.mode, "ok": True,
                           "steps": [(e.tool, e.duration_ms, bool(e.error)) for e in r.trace]}
                except Exception as e:
                    rec = {"pass": p, "q": q, "ok": False, "error": type(e).__name__, "steps": []}
                rec["wall_ms"] = round((time.perf_counter() - t) * 1000)
                rows.append(rec)
    shutdown_service()
    by_tool = defaultdict(list)
    for r in rows:
        for tool, ms, err in r["steps"]:
            by_tool[tool].append(ms)
    warm = [r["wall_ms"] for r in rows if r["pass"] > 1 and r["ok"]]
    out = {"run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "model": "none (deterministic)" if no_llm else os.getenv("GEMINI_MODEL", "default"),
           "n_runs": len(rows), "failed": sum(not r["ok"] for r in rows),
           "mode_counts": {m: sum(r.get("mode") == m for r in rows) for m in ("llm", "deterministic_fallback")},
           "wall_ms_warm_median": round(statistics.median(warm)) if warm else None,
           "wall_ms_warm_max": max(warm) if warm else None,
           "step_ms": {t: {"n": len(v), "median": round(statistics.median(v), 1), "max": round(max(v), 1)}
                       for t, v in sorted(by_tool.items())}, "runs": rows}
    name = "no_llm" if no_llm else out["model"]
    (Path(__file__).parent / "results" / f"workflow_perf_{name}.json").write_text(json.dumps(out, indent=2))
    print(json.dumps({k: v for k, v in out.items() if k != "runs"}, indent=2))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-llm", action="store_true")
    main(ap.parse_args().no_llm)
