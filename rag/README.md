# rag/: hybrid retrieval over the public document corpus
Contract: C6 in [docs/INTERFACE_CONTRACTS.md](../docs/INTERFACE_CONTRACTS.md). Data: **real public documents** (`source_kind=public`), never simulated records.

| File | Responsibility |
|---|---|
| `corpus.py` | Reads `data/manifests/public_documents.csv` and the cached text. `published_on=None` when the source states no date (8 of 21) |
| `chunking.py` | 250-word windows, 40-word overlap, `[page n]` markers kept as `page`, short lines repeated 3+ times dropped as boilerplate. Chunk ID `<doc_id>#<seq>`. Line breaks are not preserved inside a chunk |
| `index.py` | Embeds with `BAAI/bge-small-en-v1.5` (normalised, query prefix) and publishes `$AGRIINTEL_DATA_ROOT/index/<index_id>/{chunks.parquet, embeddings.npy, meta.json}`. `index_id` hashes chunk content and model, so an existing directory is reused (the embedding cache) |
| `search.py` | `KnowledgeIndex.search(query, knowledge_as_of, categories, k, mode)`: eligible chunks are selected first, then BM25 and cosine rankings (top 50 each) are fused with reciprocal rank (constant 60); at most 2 chunks per document |
| `build.py` | `python -m rag.build` builds the real index |

**Date rule:** a document dated after `knowledge_as_of` is never eligible. Undated documents are eligible and returned with `published_on=None`; they can't support a time-based claim. BM25 is built over eligible chunks only.

**Current build** (2026-12-15, this machine): `idx_d0a3b968a3e3`, 1,190 chunks, 21 documents, 384 dimensions, 2,762,673 bytes, 41.9 s, peak RSS about 570 MB.

**Verify:** `.venv/bin/python -m pytest tests/rag -q` (23 tests; 8 use invented `fixture_*` data and an offline fixture embedder, 6 use the real corpus and BGE).

**Evaluation:** [docs/rag/RETRIEVAL_EVALUATION.md](../docs/rag/RETRIEVAL_EVALUATION.md). **Abstention:** deliberately not a score threshold in `search()` (scores overlap). **Not yet built:** MCP wrapper (task 3).
