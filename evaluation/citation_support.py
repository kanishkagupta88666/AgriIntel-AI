"""Citation support on the DEVELOPMENT questions: python -m evaluation.citation_support

For each answerable question, Gemini answers from the top 5 passages of each chunking. `supported`: at least one
cited chunk contains the expected answer text. `validated`: the deterministic validator passes. Paid calls.
"""
import asyncio
import json
import os
import re
from datetime import date
from pathlib import Path

from dotenv import load_dotenv
from google import genai

from agents.llm import DEFAULT_MODEL, generate_answer
from agents.validator import validate_answer
from evaluation.retrieval_compare import SETS
from evaluation.retrieval_eval import effective_as_of
from evaluation.v2_investigation import HERE
from rag.chunking import chunk_document, section_chunks
from rag.corpus import load_documents
from rag.index import BgeEmbedder, build_index
from rag.search import KnowledgeIndex


async def run(idx, questions, model):
    rows = []
    for q in questions:
        as_of = effective_as_of(idx, q, "strict")
        passages = idx.search(q["q"], as_of, k=5)
        retrieved = any(p.doc_id in q["doc_ids"] and re.search(q["answer_regex"], p.text, re.I | re.S) for p in passages)
        try:
            a, meta = await generate_answer(q["q"], as_of, passages, model=model)
        except RuntimeError as e:
            rows.append({"id": q["id"], "error": str(e)[:120]})
            continue
        cited = [p for p in passages if p.chunk_id in a.citations]
        supported = a.answerable and any(p.doc_id in q["doc_ids"] and re.search(q["answer_regex"], p.text, re.I | re.S)
                                         for p in cited)
        rows.append({"id": q["id"], "retrieved": retrieved, "answered": a.answerable, "supported": bool(supported),
                     "validated": a.answerable and validate_answer(a.answer, a.citations, passages,
                                                                   question=q["q"]).passed,
                     "tokens_in": meta.tokens_in, "tokens_out": meta.tokens_out, "latency_ms": round(meta.latency_ms),
                     "retries": meta.attempts - 1})
    return rows


def main():
    import tempfile
    load_dotenv()
    model = os.getenv("GEMINI_MODEL", DEFAULT_MODEL)
    client = genai.Client()  # keep a reference: a temporary client closes before the request is sent
    client.models.get(model=model)
    questions = [q for n in SETS for q in json.loads((HERE / f"{n}.json").read_text())["questions"] if q["doc_ids"]]
    docs, emb = load_documents(), BgeEmbedder()
    emb._model.to("cpu")
    price = json.loads((HERE / "llm_prices.json").read_text())["models"][model]
    out = {"model": model, "run_on": date.today().isoformat(), "chunkings": {}}
    with tempfile.TemporaryDirectory() as tmp:
        for name, chunker in (("window", chunk_document), ("section", section_chunks)):
            idx = KnowledgeIndex.load(build_index(docs, emb, Path(tmp) / name, chunker), emb)
            rows = asyncio.run(run(idx, questions, model))
            ok = [r for r in rows if "error" not in r]
            summary = {k: sum(r[k] for r in ok) for k in ("retrieved", "answered", "supported", "validated", "retries")}
            summary.update(n=len(rows), errors=len(rows) - len(ok), cost_usd=round(sum(
                r["tokens_in"] * price["input_per_mtok"] + r["tokens_out"] * price["output_per_mtok"]
                for r in ok) / 1e6, 4))
            out["chunkings"][name] = {"summary": summary, "rows": rows}
            print(name, summary)
    (HERE / "results" / "citation_support.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
