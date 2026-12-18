"""One genuine v2 investigation through MCP, with its trace, cost and independent SQL checks.

    AGRIINTEL_RUNTIME=<reviewed checkout> AGRIINTEL_DATA_ROOT=logs/p04-v2-root \
        python -m evaluation.v2_investigation [--no-llm] [--runs N]

Checks the model is available before any paid call. SYNTHETIC business data.
"""
import argparse
import json
import os
import time
from datetime import date, datetime, timezone
from pathlib import Path

import duckdb
from dotenv import load_dotenv

from agents.llm import DEFAULT_MODEL, llm_available
from agents.workflow import investigate
from contracts.models import Scope
from mcp_server.client import shutdown_service

HERE = Path(__file__).parent
QUESTION = "Which dealer has the highest financial risk of missing target, why, and what should management do?"


def independent_check(root: Path, result) -> dict:
    """Observed retail and target for the focus dealer, straight from the warehouse, bypassing the services."""
    perf = result.results["get_dealer_performance"].rows[0]
    db = root / "gold" / result.results["get_dealer_performance"].data_build_id / "warehouse.duckdb"
    args = [perf["dealer_id"], perf["period_start"], perf["period_end"]]
    with duckdb.connect(str(db), read_only=True) as con:
        retail = con.execute("SELECT sum(retail_usd) FROM retail_sale WHERE dealer_id=? AND sale_date BETWEEN ? AND ?",
                             args).fetchone()[0]
        target = con.execute("SELECT sum(target_retail_usd) FROM sales_target WHERE dealer_id=? AND month BETWEEN ? "
                             "AND ?", args).fetchone()[0]
    return {"dealer_id": perf["dealer_id"], "sql_retail_usd": round(float(retail), 2),
            "tool_retail_usd": perf["retail_revenue_usd"], "sql_target_usd": round(float(target), 2),
            "tool_target_usd": perf["target_retail_usd"],
            "match": abs(float(retail) - perf["retail_revenue_usd"]) < 0.01
            and abs(float(target) - perf["target_retail_usd"]) < 0.01}


def cost_usd(model: str, trace) -> float | None:
    price = json.loads((HERE / "llm_prices.json").read_text())["models"].get(model)
    calls = [t.arguments for t in trace if t.tool == "gemini.generate" and not t.error]
    if not price or not calls:
        return None
    return round(sum((c["tokens_in"] or 0) * price["input_per_mtok"]
                     + ((c["tokens_out"] or 0) + (c["tokens_thinking"] or 0)) * price["output_per_mtok"]
                     for c in calls) / 1e6, 6)


def main(no_llm: bool, runs: int):
    load_dotenv()
    model = None
    if not no_llm:
        if not llm_available():
            raise SystemExit("blocked: no GEMINI_API_KEY")
        from google import genai
        model = os.getenv("GEMINI_MODEL", DEFAULT_MODEL)
        client = genai.Client()
        client.models.get(model=model)  # fails here, before any generation, if the model is not offered
    root = Path(os.environ["AGRIINTEL_DATA_ROOT"])
    records = []
    for _ in range(runs):
        kwargs = {}
        if no_llm:
            async def off(*a, **k):
                raise RuntimeError("live model disabled for this run")
            kwargs["generate"] = off
        t = time.perf_counter()
        r = investigate(QUESTION, Scope(as_of_date=date(2026, 10, 31)), **kwargs)
        records.append({"wall_ms": round((time.perf_counter() - t) * 1000), "route": r.route, "mode": r.mode,
                        "validation": r.validation.model_dump(), "cost_usd": cost_usd(model, r.trace),
                        "independent_sql": independent_check(root, r) if r.results else None,
                        # passage text is left out: the corpus is not stored in Git, chunk IDs resolve it
                        "result": r.model_dump(mode="json", exclude={"passages": {"__all__": {"text"}}})})
    shutdown_service()
    name = "no_llm" if no_llm else model
    out = HERE / "results" / f"v2_investigation_{name}.json"
    out.write_text(json.dumps({"run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                               "question": QUESTION, "model": name, "runs": records}, indent=1))
    for x in records:
        print(x["wall_ms"], "ms", x["route"], x["mode"], "passed" if x["validation"]["passed"] else
              f"FAILED {x['validation']['failures']}", "cost", x["cost_usd"], x["independent_sql"])
    last = records[-1]["result"]
    print(last["answer"])
    for t in last["trace"]:
        print(" ", t["tool"], t["duration_ms"], "ms", t["error"] or "", {k: v for k, v in t["arguments"].items()
              if k not in ("scope", "expected_build_id", "request_id")})
    print("->", out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-llm", action="store_true")
    ap.add_argument("--runs", type=int, default=1)
    a = ap.parse_args()
    main(a.no_llm, a.runs)
