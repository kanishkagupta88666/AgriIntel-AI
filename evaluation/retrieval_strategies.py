"""Why does hybrid lose to BM25 on held-out questions? python -m evaluation.retrieval_strategies

Diagnostic, not a tuning loop: every strategy is defined before looking at its result, and the numbers are
reported for BOTH question sets so a gain on one that disappears on the other is visible. Neither set is
independent of the implementer (see their notes), so nothing here is a final benchmark.

Strategies (all filtered before ranking, strict undated policy):
  bm25, vector            single rankers
  rrf50                   current hybrid: reciprocal rank fusion, constant 60, pool 50 per ranker
  rrf200                  same with pool 200: tests whether the right chunk is just outside the pool
  rrf_k10                 fusion constant 10: weights top ranks more
  weighted_0.7            0.7 * min-max BM25 + 0.3 * min-max cosine over the eligible chunks
  entity_rrf              entity filter before ranking (alias table below: a company named in the question limits
                          retrieval to that company's documents), then rrf50
  entity_rrf_cap3         entity_rrf with at most 3 chunks per document instead of 2
  doc_then_chunk          rank documents by their best BM25 chunk, keep the top 3 documents, then rank chunks
                          inside them with RRF
"""
import json
import re
from datetime import date
from pathlib import Path

import numpy as np

from evaluation.retrieval_eval import effective_as_of, is_hit
from rag.corpus import load_documents
from rag.index import BgeEmbedder, build_index
from rag.search import MAX_PER_DOC, KnowledgeIndex, tokenize

HERE = Path(__file__).parent


ALIASES = {  # defined from the corpus publishers before looking at results
    "AGCO": ("agco", "fendt", "massey ferguson", "precision planting", "ptx"),
    "DEERE": ("deere", "john deere"),
    "CNH": ("cnh", "case ih", "new holland"),
}


def entity_docs(idx, query):
    """doc_ids belonging to the companies named in the query, or None if no company is named."""
    q = query.lower()
    names = [k for k, al in ALIASES.items() if any(re.search(rf"\b{re.escape(a)}\b", q) for a in al)]
    if not names:
        return None
    pub = idx.frame.drop_duplicates("doc_id")
    return {r.doc_id for r in pub.itertuples() if any(n.lower() in (r.publisher + r.title).lower() for n in names)}


def _scores(idx: KnowledgeIndex, query: str, as_of: date):
    rows = idx._eligible(as_of, None, "strict")
    bm = np.asarray(idx._bm25(rows).get_scores(tokenize(query)), dtype=float)
    cos = idx.vectors[rows] @ idx.embedder.encode_query(query)
    return rows, bm, np.asarray(cos, dtype=float)


def _rrf(order_lists, k=60):
    fused = {}
    for order in order_lists:
        for r, i in enumerate(order, 1):
            fused[i] = fused.get(i, 0.0) + 1.0 / (k + r)
    return sorted(fused, key=lambda i: (-fused[i], i))


def _norm(x):
    span = x.max() - x.min()
    return (x - x.min()) / span if span else np.zeros_like(x)


def strategy_order(idx, query, as_of, name):
    rows, bm, cos = _scores(idx, query, as_of)
    if name.startswith("entity"):
        allowed = entity_docs(idx, query)
        if allowed is not None:
            keep = np.array([d in allowed for d in idx.frame["doc_id"].to_numpy()[rows]])
            if keep.any():
                bm, cos = np.where(keep, bm, 0.0), np.where(keep, cos, -1.0)
    by_bm = [i for i in np.argsort(-bm, kind="stable") if bm[i] > 0]
    by_cos = list(np.argsort(-cos, kind="stable"))
    if name == "bm25":
        order = by_bm[:50]
    elif name == "vector":
        order = by_cos[:50]
    elif name.startswith("entity"):
        order = _rrf([by_bm[:50] if False else [i for i in np.argsort(-bm, kind="stable") if bm[i] > 0][:50],
                      list(np.argsort(-cos, kind="stable"))[:50]])
    elif name == "rrf50":
        order = _rrf([by_bm[:50], by_cos[:50]])
    elif name == "rrf200":
        order = _rrf([by_bm[:200], by_cos[:200]])
    elif name == "rrf_k10":
        order = _rrf([by_bm[:50], by_cos[:50]], k=10)
    elif name == "weighted_0.7":
        order = list(np.argsort(-(0.7 * _norm(bm) + 0.3 * _norm(cos)), kind="stable"))[:50]
    elif name == "doc_then_chunk":
        docs, seen = idx.frame["doc_id"].to_numpy()[rows], []
        for i in by_bm:
            if docs[i] not in seen:
                seen.append(docs[i])
            if len(seen) == 3:
                break
        keep = [i for i in range(len(rows)) if docs[i] in seen]
        order = _rrf([[i for i in by_bm if i in set(keep)][:50], [i for i in by_cos if i in set(keep)][:50]])
    else:
        raise ValueError(name)
    return [int(rows[i]) for i in order]


def evaluate(idx, questions, name, cap=MAX_PER_DOC):
    hits5, rr = 0, []
    misses = []
    for q in (x for x in questions if x["doc_ids"]):
        as_of = effective_as_of(idx, q, "strict")
        per_doc, rank, n = {}, None, 0
        for row in strategy_order(idx, q["q"], as_of, name):
            r = idx.frame.iloc[row]
            if per_doc.get(r["doc_id"], 0) >= (3 if name == "entity_rrf_cap3" else cap):
                continue
            per_doc[r["doc_id"]] = per_doc.get(r["doc_id"], 0) + 1
            n += 1
            if r["doc_id"] in q["doc_ids"] and re.search(q["answer_regex"], r["text"], re.I | re.S):
                rank = n
                break
            if n == 10:
                break
        hits5 += rank is not None and rank <= 5
        rr.append(1 / rank if rank else 0.0)
        if rank is None or rank > 5:
            misses.append(q["id"])
    n_q = len(rr)
    return {"recall_at_5": round(hits5 / n_q, 3), "mrr": round(float(np.mean(rr)), 3), "misses": misses}


def main():
    emb = BgeEmbedder()
    from rag.index import current_index_dir
    idx = KnowledgeIndex.load(current_index_dir(), emb)
    out = {"index_id": idx.index_id, "sets": {}}
    for s in ("retrieval_questions", "heldout_questions"):
        qs = json.loads((HERE / f"{s}.json").read_text())["questions"]
        out["sets"][s] = {n: evaluate(idx, qs, n) for n in
                          ("bm25", "vector", "rrf50", "rrf200", "rrf_k10", "weighted_0.7", "doc_then_chunk", "entity_rrf", "entity_rrf_cap3")}
        for n, r in out["sets"][s].items():
            print(f"{s[:9]:9s} {n:15s} recall@5={r['recall_at_5']:<5} mrr={r['mrr']:<5} misses={r['misses']}")
    (HERE / "results" / f"retrieval_strategies_{idx.index_id}.json").write_text(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
