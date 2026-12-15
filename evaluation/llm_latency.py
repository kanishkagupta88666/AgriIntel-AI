"""Live Gemini latency samples: python -m evaluation.llm_latency --model <id> --calls N

Run once per fresh process: call 1 is the cold sample (new client, new connection), the rest are warm.
Each call answers a real question from five real retrieved passages through agents.llm.generate_answer.
Appends one JSON record per call to evaluation/results/llm_latency.jsonl. Failures are recorded as failures.
"""
import argparse
import asyncio
import json
import os
import time
from datetime import date, datetime, timezone
from pathlib import Path

from agents.llm import generate_answer
from rag.index import BgeEmbedder, current_index_dir
from rag.search import KnowledgeIndex

QUESTIONS = ["What were AGCO's net sales in the third quarter of 2026?",
             "What net farm income did USDA forecast for 2026?",
             "How did the Farm Capital Investment Index move in October?"]
OUT = Path(__file__).parent / "results" / "llm_latency.jsonl"


async def main(model: str, calls: int, process_label: str) -> None:
    os.environ["GEMINI_MODEL"] = model
    emb = BgeEmbedder()
    idx = KnowledgeIndex.load(current_index_dir(), emb)
    as_of = date(2026, 11, 30)
    for i in range(calls):
        q = QUESTIONS[i % len(QUESTIONS)]
        passages = idx.search(q, as_of, k=5)
        rec = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "model": model,
               "process": process_label, "call_in_process": i + 1, "kind": "cold" if i == 0 else "warm",
               "question_index": i % len(QUESTIONS)}
        t = time.perf_counter()
        try:
            ans, meta = await generate_answer(q, as_of, passages)
            rec.update(ok=True, latency_ms=round(meta.latency_ms), tokens_in=meta.tokens_in,
                       tokens_out=meta.tokens_out, answerable=ans.answerable)
        except RuntimeError as e:
            rec.update(ok=False, latency_ms=round((time.perf_counter() - t) * 1000), error=str(e)[:120])
        with open(OUT, "a") as fh:
            fh.write(json.dumps(rec) + "\n")
        print(rec)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--calls", type=int, default=6)
    ap.add_argument("--process", default="p1")
    a = ap.parse_args()
    asyncio.run(main(a.model, a.calls, a.process))
