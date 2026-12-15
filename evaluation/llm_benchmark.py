"""Compare Gemini candidates on identical grounded-answer tasks: python -m evaluation.llm_benchmark --models a,b

Tasks: 12 answerable (whose answer is inside the retrieved passages) and 4 unanswerable questions from evaluation/retrieval_questions.json, each answered
from the same 5 real retrieved passages. Phase 1 (4 calls in flight) scores quality; phase 2 (sequential, 5 calls
per model) measures latency without contention. Retries are bounded (1). Failures count against the model.

Scoring (all deterministic, no LLM judge):
- structured_valid: the reply parsed into the answer schema
- correct: answerable -> answerable=true and every figure in the gold sentence is in the answer;
           unanswerable -> answerable=false
- grounded: the evidence validator passed (citations are retrieved chunks, numbers are in cited passages)
- tool use is NOT measured here: the metric tools are not in this benchmark yet.
Cost needs a dated price table (evaluation/llm_prices.json). No table, no cost: nothing is estimated from memory.
"""
import argparse
import asyncio
import json
import re
import statistics
from datetime import date, datetime, timezone
from pathlib import Path

from agents.llm import generate_answer
from agents.validator import numbers_in, validate_knowledge_answer
from evaluation.retrieval_eval import effective_as_of
from rag.index import BgeEmbedder, current_index_dir
from rag.search import KnowledgeIndex

HERE = Path(__file__).parent
CANDIDATES = [f"q{i:02d}" for i in range(1, 26)]  # first 12 whose answer is in the retrieved passages are used
N_ANSWERABLE = 12
UNANSWERABLE = ["u01", "u03", "u04", "u05"]
PRICES = HERE / "llm_prices.json"


def _figures(text: str) -> set[str]:
    return numbers_in(re.sub(r"\(\d\)", " ", text))  # footnote markers such as "(1)" are not figures


def load_tasks(idx: KnowledgeIndex):
    """Answerable tasks are kept only if the gold sentence is inside the 5 passages the model will see, so a
    retrieval miss is never scored as a model error. Skipped ids are recorded."""
    qs = {q["id"]: q for q in json.loads((HERE / "retrieval_questions.json").read_text())["questions"]}
    tasks, skipped = [], []
    for qid in CANDIDATES + UNANSWERABLE:
        q = qs[qid]
        as_of = effective_as_of(idx, q, "strict")
        passages = idx.search(q["q"], as_of, k=5)
        gold = None
        if q["doc_ids"]:
            if sum(t["answerable"] for t in tasks) >= N_ANSWERABLE:
                continue
            found = next((m for p in passages if p.doc_id in q["doc_ids"]
                          if (m := re.search(q["answer_regex"], p.text, re.I | re.S))), None)
            if found is None:
                skipped.append(qid)
                continue
            gold = _figures(found.group(0))
        tasks.append({"id": qid, "q": q["q"], "as_of": as_of, "passages": passages, "answerable": bool(q["doc_ids"]),
                      "gold_figures": gold})
    return tasks, skipped


def score(task, answer, meta) -> dict:
    v = validate_knowledge_answer(answer.answer, answer.citations, task["passages"], task["q"]) \
        if answer.answerable else None
    if task["answerable"]:
        figs = task["gold_figures"]
        correct = answer.answerable and (figs is None or figs <= _figures(answer.answer))
    else:
        correct = not answer.answerable
    return {"correct": bool(correct), "grounded": (v.passed if v else True),
            "answerable": answer.answerable, "tokens_in": meta.tokens_in, "tokens_out": meta.tokens_out,
            "latency_ms": round(meta.latency_ms), "ttft_ms": round(meta.ttft_ms) if meta.ttft_ms else None,
            "attempts": meta.attempts, "timeouts": meta.timeouts}


async def run_task(sem, model, task):
    async with sem:
        try:
            a, meta = await generate_answer(task["q"], task["as_of"], task["passages"], model=model, retries=1)
            return {"id": task["id"], "structured_valid": True, **score(task, a, meta)}
        except Exception as e:  # any failure is a failed call for that model, never a crashed benchmark
            msg = str(e) if isinstance(e, RuntimeError) else f"{type(e).__name__}"
            return {"id": task["id"], "structured_valid": "schema" not in msg and None, "failed": True,
                    "error": msg[:120], "correct": False, "grounded": False,
                    "timeouts": msg.count("504") + msg.count("timeout")}


def summarize(rows, latency_rows):
    ok = [r for r in rows if not r.get("failed")]
    lat = [r["latency_ms"] for r in latency_rows if not r.get("failed")]
    ttft = [r["ttft_ms"] for r in latency_rows if r.get("ttft_ms")]
    return {"tasks": len(rows), "failed_calls": len(rows) - len(ok),
            "correct": sum(r["correct"] for r in rows), "grounded": sum(r["grounded"] for r in ok),
            "structured_valid": sum(bool(r["structured_valid"]) for r in rows),
            "timeouts": sum(r.get("timeouts", 0) for r in rows + latency_rows),
            "tokens_in_total": sum(r.get("tokens_in") or 0 for r in ok),
            "tokens_out_total": sum(r.get("tokens_out") or 0 for r in ok),
            "latency_samples": len(latency_rows), "latency_failed": sum(bool(r.get("failed")) for r in latency_rows),
            "latency_ms_median": round(statistics.median(lat)) if lat else None,
            "latency_ms_max": max(lat) if lat else None,
            "ttft_ms_median": round(statistics.median(ttft)) if ttft else None}


async def main(models: list[str]):
    emb = BgeEmbedder()
    idx = KnowledgeIndex.load(current_index_dir(), emb)
    tasks, skipped = load_tasks(idx)
    sem = asyncio.Semaphore(4)
    quality = {m: await asyncio.gather(*(run_task(sem, m, t) for t in tasks)) for m in models}
    lat_sem = asyncio.Semaphore(1)
    latency = {m: [await run_task(lat_sem, m, tasks[i]) for i in range(5)] for m in models}
    prices = json.loads(PRICES.read_text()) if PRICES.exists() else {}
    out = {"run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "index_id": idx.index_id,
           "n_answerable": sum(t["answerable"] for t in tasks), "n_unanswerable": len(UNANSWERABLE),
           "skipped_retrieval_misses": skipped, "task_ids": [t["id"] for t in tasks], "prices_file": bool(prices),
           "models": {}}
    for m in models:
        s = summarize(quality[m], latency[m])
        p = prices.get("models", {}).get(m)
        if p:
            s["estimated_cost_usd_for_tasks"] = round(
                (s["tokens_in_total"] * p["input_per_mtok"] + s["tokens_out_total"] * p["output_per_mtok"]) / 1e6, 5)
        out["models"][m] = {"summary": s, "quality_rows": quality[m], "latency_rows": latency[m]}
        print(m, s)
    path = HERE / "results" / "llm_benchmark.json"
    if path.exists():  # keep other models' earlier results when the task set is unchanged
        old = json.loads(path.read_text())
        if old.get("task_ids") == out["task_ids"]:
            out["models"] = {**{m: b for m, b in old["models"].items() if m not in out["models"]}, **out["models"]}
    path.write_text(json.dumps(out, indent=2, default=str))


def add_costs() -> None:
    """Recompute estimated_cost_usd_for_tasks in the saved results from the price table (no API calls)."""
    path = HERE / "results" / "llm_benchmark.json"
    out, prices = json.loads(path.read_text()), json.loads(PRICES.read_text())["models"]
    for m, blob in out["models"].items():
        s, p = blob["summary"], prices.get(m)
        s.pop("estimated_cost_usd_for_tasks", None)
        if p:
            s["estimated_cost_usd_for_tasks"] = round(
                (s["tokens_in_total"] * p["input_per_mtok"] + s["tokens_out_total"] * p["output_per_mtok"]) / 1e6, 5)
    out["prices_file"] = True
    path.write_text(json.dumps(out, indent=2))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--models")
    ap.add_argument("--costs-only", action="store_true")
    a = ap.parse_args()
    add_costs() if a.costs_only else asyncio.run(main(a.models.split(",")))
