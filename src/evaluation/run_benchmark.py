"""Run the 50-question benchmark or the 136-question matrix through the multi-agent graph and the single agent.

    python -m evaluation.run_benchmark --set 50 --limit 3 --offline

Both systems get the same questions, as-of date, data build, index, validator and, when live, model. A full live
run makes paid calls: start one deliberately. Correctness, evidence support, citation correctness and action
feasibility need reviewed expected answers or a judge run with human agreement; neither exists, so they are null.
"""
import argparse
import json
import os
import re
import statistics
import sys
import time
from datetime import date
from pathlib import Path

HERE = Path(__file__).parent
MATRIX = HERE.parents[1] / "docs" / "data" / "DATA_QUESTION_COVERAGE.md"
PRICES = json.loads((HERE / "llm_prices.json").read_text())["models"]


def load_cases(which: str) -> list[dict]:
    if which == "50":
        questions = json.loads((HERE / "independent_50_questions.json").read_text())["questions"]
        return [{"id": q["question_id"], "question": q["text"], "capability": q["capability"],
                 "must_abstain": q["expected_answer_type"] == "abstain", "expected_tools": []} for q in questions]
    cases = []
    for line in MATRIX.read_text().splitlines():
        cell = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cell) >= 13 and re.fullmatch(r"[A-Z]+-\d+", cell[0]):
            cases.append({"id": cell[0], "question": cell[1], "capability": cell[2], "must_abstain": cell[11] == "D",
                          "expected_tools": re.findall(r"\b(?:get|predict|rank|explain|search|evaluate|forecast|compare|"
                                                       r"simulate|find|query)_\w+", cell[7])})
    return cases


def cost(models: dict, tokens_in: int, tokens_out: int) -> float | None:
    """Estimated from the listed prices; None when a model used has no listed price."""
    if not (tokens_in or tokens_out):
        return 0.0
    used = [PRICES.get(m) for m in set(models.values())]
    if not used or None in used:
        return None
    price = max(used, key=lambda p: p["input_per_mtok"])  # conservative when agents used different models
    return (tokens_in * price["input_per_mtok"] + tokens_out * price["output_per_mtok"]) / 1e6


def score(cases: list[dict], rows: list[dict]) -> dict:
    by_id = {c["id"]: c for c in cases}
    mean = lambda values: round(sum(values) / len(values), 3) if values else None
    costs = [r["cost_usd"] for r in rows]
    return {"cases": len(rows),
            "abstention_accuracy": mean([r["abstained"] == by_id[r["id"]]["must_abstain"] for r in rows]),
            "tool_selection_accuracy": mean([set(by_id[r["id"]]["expected_tools"]) <= set(r["tools"]) for r in rows
                                             if by_id[r["id"]]["expected_tools"] and not by_id[r["id"]]["must_abstain"]]),
            "deterministic_check_pass_rate": mean([bool(r["passed"]) for r in rows]),
            "median_ms": statistics.median(r["ms"] for r in rows) if rows else None,
            "tokens_in": sum(r["tokens_in"] for r in rows), "tokens_out": sum(r["tokens_out"] for r in rows),
            "estimated_cost_usd": None if None in costs else round(sum(costs), 6),
            "answer_correctness": None, "evidence_support": None, "citation_correctness": None,
            "action_feasibility": None}


def _multi(question: str, scope):
    from agents.trace import summarize
    from agents.workflow import investigate
    started = time.perf_counter()
    result = investigate(question, scope)
    t = summarize(result)
    return {"answer": result.answer, "abstained": result.route == "abstain", "passed": result.validation.passed,
            "tools": [c["tool"] for c in t.tool_calls], "agents": t.agents_invoked, "evidence_ids": t.evidence_ids,
            "tokens_in": t.tokens_in, "tokens_out": t.tokens_out, "cost_usd": cost(t.models, t.tokens_in, t.tokens_out),
            "ms": round((time.perf_counter() - started) * 1000)}


def _single(question: str, scope):
    from agents.llm import generate_answer, llm_available
    from agents.models import RECOMMEND, model_for
    from evaluation import single_agent
    model = model_for(RECOMMEND)

    async def generate(*args, **kwargs):
        return await generate_answer(*args, model=model, **kwargs)
    out = single_agent.run(question, scope, generate if llm_available() else None)
    tokens_in, tokens_out = out["tokens_in"] or 0, out["tokens_out"] or 0
    return {**out, "abstained": not out["answered"], "tokens_in": tokens_in, "tokens_out": tokens_out,
            "cost_usd": cost({"single": model}, tokens_in, tokens_out)}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--set", choices=("50", "136"), required=True)
    ap.add_argument("--system", choices=("multi", "single", "both"), default="both")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--only", nargs="*", help="case IDs")
    ap.add_argument("--as-of", default="2026-10-31")
    ap.add_argument("--offline", action="store_true", help="no model calls")
    ap.add_argument("--out", help="default: logs/benchmark_<set>.json")
    args = ap.parse_args()
    if args.offline:
        os.environ["GEMINI_API_KEY"] = ""
    from agents.llm import llm_available
    from contracts.models import Scope
    cases = [c for c in load_cases(args.set) if not args.only or c["id"] in args.only][:args.limit]
    scope, live = Scope(as_of_date=date.fromisoformat(args.as_of)), llm_available()
    report = {"set": args.set, "run_on": date.today().isoformat(), "as_of": args.as_of, "live_model": live,
              "systems": {}}
    for name in ("multi", "single") if args.system == "both" else (args.system,):
        rows = []
        for case in cases:
            try:
                rows.append({"id": case["id"], **(_multi if name == "multi" else _single)(case["question"], scope)})
            except Exception as e:  # a crash is a result to report, not a reason to lose the run
                rows.append({"id": case["id"], "error": f"{type(e).__name__}: {str(e)[:200]}", "abstained": False,
                             "passed": False, "tools": [], "ms": 0, "tokens_in": 0, "tokens_out": 0, "cost_usd": None})
            print(name, case["id"], rows[-1].get("error", "ok"), flush=True)
        metrics = score(cases, rows)
        if name == "single" and not live:  # without a model the baseline answers nothing, so these mean nothing
            metrics.update(abstention_accuracy=None, deterministic_check_pass_rate=None)
        report["systems"][name] = {"metrics": metrics, "rows": rows}
    out = Path(args.out or HERE.parents[1] / "logs" / f"benchmark_{args.set}.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=1, default=str))
    print(json.dumps({k: v["metrics"] for k, v in report["systems"].items()}, indent=1), f"\n-> {out}")


if __name__ == "__main__":
    sys.exit(main())
