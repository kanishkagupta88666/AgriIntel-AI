"""Retrieval alternatives on the DEVELOPMENT questions only: python -m evaluation.retrieval_compare

chunking {window, section} x method {bm25, vector, hybrid} x entity filter {on, off}, plus a period filter and a
cross-encoder reranker on top of each chunking. Strict historical eligibility throughout. Both question sets were
written by the implementer and have been used for design, so these numbers choose between options; they are not
acceptance evidence. Indexes are built in a temporary directory, never published.
"""
import json
import re
import statistics
import tempfile
import time
from datetime import date
from pathlib import Path

from evaluation.retrieval_eval import K_MRR, K_RECALL, effective_as_of, is_hit
from rag.chunking import chunk_document, section_chunks
from rag.corpus import load_documents
from rag.index import BgeEmbedder, build_index
from rag.search import MODES, KnowledgeIndex

HERE = Path(__file__).parent
SETS = ("retrieval_questions", "heldout_questions")
RERANKER = "cross-encoder/ms-marco-MiniLM-L-6-v2"
POOL = 30
_QUARTER = {"first": 1, "second": 2, "third": 3, "fourth": 4, "q1": 1, "q2": 2, "q3": 3, "q4": 4}
_PERIOD_Q = re.compile(r"\b(first|second|third|fourth|q[1-4])(?:[ -]quarter)?(?: of)?(?: fiscal)? (20\d\d)\b", re.I)
_PERIOD_Y = re.compile(r"\b(?:fiscal|full[ -]year|fy)(?: year)? ?(20\d\d)\b", re.I)


def period_docs(query: str) -> str | None:
    """Regex over doc_id for the period a question names: 'q3 2026' -> *2026q3, 'fiscal 2025' -> *fy2025 or *2025q4."""
    m = _PERIOD_Q.search(query)
    if m:
        return rf"(?:{m.group(2)}q{_QUARTER[m.group(1).lower()]})$"
    m = _PERIOD_Y.search(query)
    return rf"(?:fy{m.group(1)}|{m.group(1)}q4)$" if m else None


def with_period(hits, query):
    """Stable re-order: documents for the named period first. Nothing is removed, so it can't empty a result."""
    pattern = period_docs(query)
    return hits if not pattern else sorted(hits, key=lambda p: re.search(pattern, p.doc_id) is None)


def score(questions, idx, retrieve) -> dict:
    hits5, rr, lat, late = 0, [], [], 0
    answerable = [q for q in questions if q["doc_ids"]]
    for q in questions:
        as_of = effective_as_of(idx, q, "strict")
        t = time.perf_counter()
        ranked = retrieve(q["q"], as_of)[:K_MRR]
        lat.append((time.perf_counter() - t) * 1000)
        late += sum((idx.published_on(p.doc_id) or idx.retrieved_on(p.doc_id)) > as_of for p in ranked)
        if q["doc_ids"]:
            rank = next((i for i, p in enumerate(ranked, 1) if is_hit(p, q)), None)
            hits5 += rank is not None and rank <= K_RECALL
            rr.append(1 / rank if rank else 0.0)
    return {"recall_at_5": round(hits5 / len(answerable), 3), "mrr": round(statistics.mean(rr), 3),
            "n_answerable": len(answerable), "late_documents": late, "median_ms": round(statistics.median(lat), 1)}


def main():
    from sentence_transformers import CrossEncoder
    sets = {n: json.loads((HERE / f"{n}.json").read_text())["questions"] for n in SETS}
    docs, emb, ce = load_documents(), BgeEmbedder(), CrossEncoder(RERANKER, device="cpu")  # GPU is shared
    emb._model.to("cpu")  # the GPU is shared with other processes and ran out of memory
    out = {"run_on": date.today().isoformat(), "reranker": RERANKER, "rerank_pool": POOL, "device": "cpu", "variants": []}
    with tempfile.TemporaryDirectory() as tmp:
        for name, chunker in (("window", chunk_document), ("section", section_chunks)):
            idx = KnowledgeIndex.load(build_index(docs, emb, Path(tmp) / name, chunker), emb)
            idx.search("warm up", date(2026, 10, 31))

            def search(mode, entity, k=K_MRR):
                return lambda q, a: idx.search(q, a, k=k, mode=mode, entity_filter=entity)

            def rerank(q, a):
                pool = idx.search(q, a, k=POOL, mode="hybrid")
                s = ce.predict([(q, p.text) for p in pool], show_progress_bar=False)
                return [pool[i] for i in (-s).argsort(kind="stable")]

            variants = [(m, e, "none", search(m, e)) for m in MODES for e in (True, False)]
            variants += [(m, True, "period", lambda q, a, m=m: with_period(search(m, True, POOL)(q, a), q))
                         for m in ("bm25", "hybrid")]
            variants.append(("hybrid", True, "rerank", rerank))
            for mode, entity, extra, fn in variants:
                row = {"chunking": name, "chunks": len(idx.frame), "method": mode, "entity_filter": entity,
                       "extra": extra, **{s: score(q, idx, fn) for s, q in sets.items()}}
                out["variants"].append(row)
                a, b = row[SETS[0]], row[SETS[1]]
                print(f"{name:7s} {mode:6s} entity={entity!s:5s} {extra:6s} dev1 r5={a['recall_at_5']} mrr={a['mrr']} | "
                      f"dev2 r5={b['recall_at_5']} mrr={b['mrr']} | {b['median_ms']}ms late={a['late_documents'] + b['late_documents']}")
    (HERE / "results" / "retrieval_compare.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
