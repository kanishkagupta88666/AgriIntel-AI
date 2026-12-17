"""Score frozen passage labels on existing indexes offline; write JSON to stdout."""

import argparse
import csv
import hashlib
import json
import math
import os
import time
from collections import Counter
from datetime import date
from pathlib import Path

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
import numpy as np

from pipelines.public_data.fetch_documents import html_text, pdf_text
from rag.index import BgeEmbedder
from rag.search import KnowledgeIndex

HERE = Path(__file__).parent
K = 5
METRICS = ("hit", "recall", "precision", "rr", "ap", "ndcg")
FROZEN = {
    "retrieval_v1.json": "b189c7ce8089ec795881b4896ebf4a449a5fe56d2645278e35733462fa92b4af",
    "retrieval_negative_v1.json": "8aace8ef4bbd4e28476de63d7e7c21cf965eadfc7f7ebfc898e654a6eb2d2b8d",
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def passage_scores(retrieved, labels):
    grades = [labels.get(key, 0) for key in retrieved]
    positions = [i for i, grade in enumerate(grades, 1) if grade == 2]
    relevant = sum(g == 2 for g in labels.values())

    def dcg(values):
        return sum((2**v - 1) / math.log2(i + 1) for i, v in enumerate(values, 1))

    return {
        "hit": int(bool(positions)),
        "recall": len(positions) / relevant,
        "precision": len(positions) / K,
        "rr": 1 / positions[0] if positions else 0,
        "ap": sum(i / rank for i, rank in enumerate(positions, 1)) / min(K, relevant),
        "ndcg": dcg(grades) / dcg(sorted(labels.values(), reverse=True)[:K]),
        "recovered": len(positions),
        "relevant": relevant,
    }


def intervals(observations, samples):
    def summarize(values):
        means = values[samples].mean(axis=1)
        return [round(float(v), 5) for v in (values.mean(), *np.percentile(means, [2.5, 97.5]))]

    return {metric: summarize(np.array([row[metric] for row in observations])) for metric in METRICS}


def audit_inputs(documents, source_root):
    counts = Counter()
    pdf_pages = {}
    for doc_id, document in documents.items():
        path = source_root / document["local_path"]
        text = (source_root / f"data/knowledge_base/public/{doc_id}.txt").read_text()
        assert path.stat().st_size == int(document["bytes"]) and digest(path) == document["sha256"]
        counts["character_count_mismatch"] += len(text) != int(document["record_count"])
        assert all(document[key] for key in ("url", "title", "publisher", "license_notes", "retrieved_utc"))
        if path.suffix == ".pdf":
            replay = pdf_text(path)
            for part in text.split("[page ")[1:]:
                page, contents = part.split("]", 1)
                pdf_pages[int(page)] = " ".join(contents.split())
        else:
            replay, _ = html_text(path.read_bytes())
        counts["replay_exact"] += text == replay
        counts["raw_hash_and_size_match"] += 1
        counts["undated"] += document["publication_date"] == "not stated"
        counts["has_period_bounds"] += bool(document["coverage_start"] and document["coverage_end"])
        counts["inline_xbrl_text"] += "fasb.org/us-gaap" in text
        counts["flattened_years"] += "20262025" in text or "20252024" in text
    return dict(counts, pdf_pages=len(pdf_pages)), pdf_pages


def inspect_index(index, documents, model, pdf_pages):
    frame = index.frame
    assert documents.keys() == set(frame.doc_id) and frame.chunk_id.is_unique
    assert index.vectors.shape == (len(frame), 384)
    assert np.allclose(np.linalg.norm(index.vectors, axis=1), 1, atol=1e-5)
    for row in frame.itertuples():
        document = documents[row.doc_id]
        assert (row.url, row.title, row.publisher, row.category) == (
            document["url"], document["title"], document["publisher"], document["kind"]
        )
        assert (str(row.published_on) if isinstance(row.published_on, str) else "not stated") == document["publication_date"][:10]
        assert str(row.retrieved_on) == document["retrieved_utc"][:10]
        assert hashlib.sha256(row.text.encode()).hexdigest() == row.sha256

    # Use actual model tokenization, including [CLS] and [SEP], with truncation disabled.
    lengths = np.array([
        len(ids) for ids in model.tokenizer(frame.text.tolist(), truncation=False, padding=False,
                                            add_special_tokens=True, verbose=False)["input_ids"]
    ])
    limit = model.max_seq_length
    maximum = int(lengths.argmax())
    by_class = {}
    for category, group in frame.groupby("category"):
        sizes = lengths[group.index]
        by_class[category] = {"total": len(sizes), "over_limit": int((sizes > limit).sum())}
    page_rows = frame[frame.page.notna()]
    # A later-page text anchor in a chunk means the start-page label alone may be ambiguous.
    examples = {}
    for row in page_rows.itertuples():
        page = int(row.page)
        tail = " ".join(row.text.split()[-12:])
        if tail and tail not in pdf_pages[page] and tail in pdf_pages.get(page + 1, ""):
            examples[row.chunk_id] = page
    return {
        "count": len(frame),
        "limit": int(limit),
        "min_p25_p50_p75_p90_p95_p99_max": np.percentile(lengths, [0, 25, 50, 75, 90, 95, 99, 100]).tolist(),
        "over_limit": int((lengths > limit).sum()),
        "over_350": int((lengths > 350).sum()),
        "total_tokens": int(lengths.sum()),
        "excess_tokens": int((lengths - limit).clip(min=0).sum()),
        "max_chunk": frame.chunk_id.iloc[maximum],
        "by_class": by_class,
        "page_tagged": len(page_rows),
        "pdf_tail_on_next_page": len(examples),
        "pdf_example_start_page": next(iter(examples.items()), None),
        "xbrl_chunks": int(frame.text.str.contains("fasb.org/us-gaap", regex=False).sum()),
    }


def date_gate(document):
    raw = document["publication_date"]
    return (document["retrieved_utc"] if raw == "not stated" else raw)[:10]


def run_variant(index, name, mode, positive, negative, documents, samples):
    by_id = dict(zip(index.frame.chunk_id, index.frame.text))

    def search(query):
        started = time.perf_counter()
        hits = index.search(query["question"], date.fromisoformat(query["knowledge_as_of"]),
                            k=K, mode=mode, undated="strict", entity_filter=True)
        elapsed = (time.perf_counter() - started) * 1000
        return hits, round(elapsed, 3)

    _, first_ms = search(positive[0])
    # Prime all eligibility-specific IDF caches before measuring warm calls.
    for query in positive[1:]:
        search(query)
    counts = Counter()
    measured, controls = [], []
    for query in positive + negative:
        hits, elapsed = search(query)
        ids = [p.chunk_id for p in hits]
        assert len(ids) == len(set(ids)) <= K
        for p in hits:
            meta = documents[p.doc_id]
            counts["passages"] += 1
            counts["ineligible"] += date_gate(meta) > query["knowledge_as_of"]
            counts["wrong_reference"] += (
                p.chunk_id.split("#")[0] != p.doc_id or p.text != by_id[p.chunk_id] or p.url != meta["url"]
                or p.title != meta["title"] or p.publisher != meta["publisher"]
            )
            counts["missing_index_id"] += p.index_id is None
            counts["missing_source_version"] += p.source_version is None
        entry = {"id": query["id"], "ms": elapsed, "hits": ids}
        if "excluded_document" in query:
            entry["leaked"] = any(p.doc_id == query["excluded_document"] for p in hits)
            controls.append(entry)
        else:
            labels = {f"{query['source_id']}#{int(seq):04}": grade for seq, grade in query[name].items()}
            assert labels.keys() <= by_id.keys()
            assert date_gate(documents[query["source_id"]]) <= query["knowledge_as_of"]
            entry.update(passage_scores(ids, labels))
            measured.append(entry)
    latencies = sorted(row["ms"] for row in measured)
    return {
        "means_and_95pct": intervals(measured, samples),
        "positives": len(measured),
        "hits": sum(row["hit"] for row in measured),
        "recovered": sum(row["recovered"] for row in measured),
        "relevant": sum(row["relevant"] for row in measured),
        "first_search_ms": first_ms,
        "warm_p50_p95_ms": [float(np.median(latencies)), latencies[math.ceil(.95 * len(latencies)) - 1]],
        "checks": dict(counts),
        "positive_queries": measured,
        "negative_queries": controls,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--index-root", type=Path, required=True)
    parser.add_argument("--source-root", type=Path, required=True)
    args = parser.parse_args()
    for filename, sha in FROZEN.items():
        assert digest(HERE / filename) == sha, f"Changed labels: {filename}"
    labels = json.loads((HERE / "retrieval_v1.json").read_text())
    positive = labels["questions"]
    negative = json.loads((HERE / "retrieval_negative_v1.json").read_text())["questions"]
    with open("data/manifests/public_documents.csv", newline="") as file:
        documents = {row["source_id"]: row for row in csv.DictReader(file) if row["status"] == "ok"}
    summary, pages = audit_inputs(documents, args.source_root)
    result = {"frozen": FROZEN, "sources": summary, "indexes": {}, "variants": {}, "contrasts": {}}
    samples = np.random.default_rng(20261217).integers(len(positive), size=(10000, len(positive)))
    started = time.perf_counter()
    embedder = BgeEmbedder()
    embedder._model.to("cpu")
    result["model_init_ms"] = round((time.perf_counter() - started) * 1000, 3)
    versions = {}
    eligibility = {}
    for name, meta in labels["indexes"].items():
        path = args.index_root / meta["id"]
        for file, sha in meta["sha256"].items():
            assert digest(path / file) == sha, f"Corpus mismatch in {path / file}"
        for mode in ("bm25", "vector", "hybrid"):
            started = time.perf_counter()
            index = KnowledgeIndex.load(path, embedder)
            load_ms = round((time.perf_counter() - started) * 1000, 3)
            assert index.index_id == meta["id"]
            if mode == "bm25":
                result["indexes"][name] = inspect_index(index, documents, embedder._model, pages)
                versions[name] = dict(zip(index.frame.chunk_id, index.frame.sha256))
                for query in positive + negative:
                    # Verify the candidate mask against the manifest independently of returned ranks.
                    when = query["knowledge_as_of"]
                    expected = {doc for doc, row in documents.items() if date_gate(row) <= when}
                    rows = index._eligible(date.fromisoformat(when), None)
                    assert set(index.frame.iloc[rows].doc_id) == expected
                    company = index.entity_docs(query["question"])
                    if company and company & expected:
                        expected &= company
                    assert eligibility.setdefault(query["id"], sorted(expected)) == sorted(expected)
            variant = run_variant(index, name, mode, positive, negative, documents, samples)
            variant["index_load_ms"] = load_ms
            result["variants"][f"{name}_{mode}"] = variant

    result["eligible_docs"] = eligibility
    shared_ids = versions["section"].keys() & versions["window"].keys()
    result["shared_ids"] = len(shared_ids)
    result["shared_ids_changed_text"] = sum(versions["section"][c] != versions["window"][c] for c in shared_ids)
    proposed = result["variants"]["section_hybrid"]["positive_queries"]
    for other in ("window_hybrid", "section_bm25"):
        baseline = result["variants"][other]["positive_queries"]
        diff = [{m: first[m] - second[m] for m in METRICS}
                for first, second in zip(proposed, baseline, strict=True)]
        result["contrasts"][f"section_hybrid_minus_{other}"] = intervals(diff, samples)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
