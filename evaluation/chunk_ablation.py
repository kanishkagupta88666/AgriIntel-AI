"""Staged chunking ablation on the DEVELOPMENT questions only: python -m evaluation.chunk_ablation

Stage A: base chunker x token cap. Stage B: overlap at the best cap. Stage C: page-aware, table-aware and hard
splitting at the best cap. Uncapped rows are the earlier baselines, whose long chunks the embedder truncates.
Every index is built in a temporary directory and deleted; nothing is published. The questions were written by the
implementer, so these numbers choose between options and are not acceptance evidence.
"""
import functools
import json
import resource
import statistics
import tempfile
import time
from datetime import date
from pathlib import Path

from evaluation.retrieval_compare import HERE, SETS, score
from rag.chunking import _PAGE, Chunk, chunk_document, section_chunks
from rag.corpus import load_documents
from rag.index import BgeEmbedder, build_index
from rag.search import KnowledgeIndex

MODEL_LIMIT = 512


def whole_document(doc):
    """No structure at all: the hard token split does all the work (no page numbers)."""
    text = " ".join(w for ln in doc.text.splitlines() if not _PAGE.match(ln.strip()) for w in ln.split())
    return [Chunk(f"{doc.doc_id}#0000", doc.doc_id, 0, None, text, "")]


def named(fn, name, **kw):
    f = functools.partial(fn, **kw) if kw else fn
    f = functools.partial(f)
    f.__name__ = name
    return f


BASES = {"window": named(chunk_document, "window"), "section": named(section_chunks, "section"),
         "page": named(section_chunks, "section_page", page_aware=True),
         "table": named(section_chunks, "section_table", table_aware=True), "hard": named(whole_document, "hard")}


def evaluate(docs, emb, sets, base, cap, overlap):
    with tempfile.TemporaryDirectory() as tmp:
        t = time.perf_counter()
        path = build_index(docs, emb, Path(tmp), BASES[base], cap=cap, overlap=overlap)
        seconds = time.perf_counter() - t
        idx = KnowledgeIndex.load(path, emb)
        tokens = sorted(idx.frame["tokens"].astype(int))
        idx.search("warm up", date(2026, 10, 31))
        row = {"base": base, "cap": None if cap > 10_000 else cap, "overlap": overlap, "chunks": len(tokens),
               "tokens_median": tokens[len(tokens) // 2], "tokens_max": tokens[-1],
               "over_model_limit": sum(n > MODEL_LIMIT for n in tokens),
               "tokens_lost_to_truncation": sum(max(n - MODEL_LIMIT, 0) for n in tokens),
               "build_seconds": round(seconds, 1), "bytes": sum(f.stat().st_size for f in path.iterdir()),
               "peak_rss_mb_process": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6),
               **{s: score(q, idx, lambda text, a: idx.search(text, a, k=10)) for s, q in sets.items()}}
    n = sum(row[s]["n_answerable"] for s in SETS)
    row["recall_at_5"] = round(sum(row[s]["recall_at_5"] * row[s]["n_answerable"] for s in SETS) / n, 3)
    row["mrr"] = round(statistics.mean(row[s]["mrr"] for s in SETS), 3)
    print(f"{base:8s} cap={row['cap']} overlap={overlap} chunks={row['chunks']} max={row['tokens_max']} "
          f"r@5={row['recall_at_5']} mrr={row['mrr']} build={row['build_seconds']}s", flush=True)
    return row


def main():
    sets = {n: json.loads((HERE / f"{n}.json").read_text())["questions"] for n in SETS}
    docs, emb = load_documents(), BgeEmbedder()
    emb._model.to("cpu")  # the GPU is shared with other processes
    best = lambda rows: max(rows, key=lambda r: (r["recall_at_5"], r["mrr"], -r["chunks"]))
    run = lambda *a: evaluate(docs, emb, sets, *a)
    rows = [run(b, 10**6, 32) for b in ("window", "section")]
    stage_a = [run(b, cap, 32) for b in ("window", "section") for cap in (128, 256, 384, 480)]
    top = best(stage_a)
    stage_b = [run(top["base"], top["cap"], o) for o in (0, 64)]
    top = best([top, *stage_b])
    stage_c = [run(b, top["cap"], top["overlap"]) for b in ("page", "table", "hard")]
    chosen = best([top, *stage_c])
    out = {"run_on": date.today().isoformat(), "device": "cpu", "questions": "development sets only",
           "chosen": {k: chosen[k] for k in ("base", "cap", "overlap")}, "variants": rows + stage_a + stage_b + stage_c}
    (HERE / "results" / "chunk_ablation.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
