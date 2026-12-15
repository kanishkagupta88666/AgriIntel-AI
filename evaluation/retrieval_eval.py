"""Retrieval evaluation: python -m evaluation.retrieval_eval

Answerable questions: Recall@5 and MRR for bm25, vector and hybrid. A hit needs the right
document AND the answer text inside the passage. Unanswerable questions: leakage check and
the signal values an abstention rule would use. Latency is wall-clock for one search() call
including query embedding.
"""
import json
import re
import statistics
import time
from datetime import date
from pathlib import Path

import numpy as np

from rag.corpus import load_documents
from rag.index import BgeEmbedder, build_index
from rag.search import MODES, KnowledgeIndex

HERE = Path(__file__).parent
K_RECALL, K_MRR, REPEATS = 5, 10, 5


def is_hit(passage, q) -> bool:
    return passage.doc_id in q["doc_ids"] and re.search(q["answer_regex"], passage.text, re.I | re.S) is not None


def evaluate(idx: KnowledgeIndex, questions: list[dict]) -> dict:
    answerable = [q for q in questions if q["doc_ids"]]
    out = {"modes": {}, "n_answerable": len(answerable), "n_unanswerable": len(questions) - len(answerable)}
    for mode in MODES:
        recall, rr, lat, per_q = 0, [], [], []
        for q in answerable:
            as_of = date.fromisoformat(q["as_of"])
            ranked = idx.search(q["q"], as_of, k=K_MRR, mode=mode)
            rank = next((i for i, p in enumerate(ranked, 1) if is_hit(p, q)), None)
            recall += rank is not None and rank <= K_RECALL
            rr.append(1 / rank if rank else 0.0)
            per_q.append({"id": q["id"], "rank": rank})
            for _ in range(REPEATS):
                t = time.perf_counter()
                idx.search(q["q"], as_of, k=K_RECALL, mode=mode)
                lat.append((time.perf_counter() - t) * 1000)
        out["modes"][mode] = {
            "recall_at_5": round(recall / len(answerable), 3), "mrr": round(statistics.mean(rr), 3),
            "misses": [p["id"] for p in per_q if p["rank"] is None or p["rank"] > K_RECALL],
            "latency_ms": {"n": len(lat), "median": round(statistics.median(lat), 1),
                           "p95": round(float(np.percentile(lat, 95)), 1)},
            "per_question_rank": per_q}
    # Signals an abstention rule could use, for answerable (best hit) and unanswerable questions.
    sig = {"answerable": [], "unanswerable": []}
    leaks = []
    for q in questions:
        as_of = date.fromisoformat(q["as_of"])
        top = idx.ranked(q["q"], as_of, "hybrid")[:1]
        cos = idx.vector_top_cosine(q["q"], as_of)
        sig["answerable" if q["doc_ids"] else "unanswerable"].append(
            {"id": q["id"], "top_cosine": round(cos, 3), "top_bm25": round(top[0]["bm25"] or 0.0, 2) if top else 0.0})
        for mode in MODES:
            late = [p.doc_id for p in idx.search(q["q"], as_of, k=K_MRR, mode=mode)
                    if idx.published_on(p.doc_id) and idx.published_on(p.doc_id) > as_of]
            leaks += late
    out["abstention_signals"] = sig
    out["documents_after_as_of_returned"] = len(leaks)
    return out


def main() -> None:
    emb = BgeEmbedder()
    t = time.perf_counter()
    idx = KnowledgeIndex.load(build_index(load_documents(), emb), emb)
    load_s = time.perf_counter() - t
    questions = json.loads((HERE / "retrieval_questions.json").read_text())["questions"]
    t = time.perf_counter()
    idx.search("warm up", date(2026, 10, 31))
    cold_ms = (time.perf_counter() - t) * 1000
    result = {"index_id": idx.index_id, "chunks": len(idx.frame), "evaluated_on": date.today().isoformat(),
              "index_load_seconds": round(load_s, 1), "first_search_ms_after_load": round(cold_ms, 1),
              **evaluate(idx, questions)}
    path = HERE / "results" / f"retrieval_{idx.index_id}.json"
    path.write_text(json.dumps(result, indent=2))
    for m, r in result["modes"].items():
        print(f"{m:7s} recall@5={r['recall_at_5']}  mrr={r['mrr']}  misses={r['misses']}  latency={r['latency_ms']}")
    print("late documents returned:", result["documents_after_as_of_returned"], "->", path)


if __name__ == "__main__":
    main()
