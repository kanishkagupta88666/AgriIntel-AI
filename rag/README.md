# rag/: hybrid retrieval over the public document corpus
Contract: C6 in [docs/INTERFACE_CONTRACTS.md](../docs/INTERFACE_CONTRACTS.md). Data: **real public documents** (`source_kind=public`), never simulated records.

| File | Responsibility |
|---|---|
| `corpus.py` | Reads `data/manifests/public_documents.csv` and the cached text. `published_on=None` when the source states no date (8 of 27) |
| `chunking.py` | 250-word windows, 40-word overlap, `[page n]` markers kept as `page`, short lines repeated 3+ times dropped as boilerplate. Chunk ID `<doc_id>#<seq>`. Line breaks are not preserved inside a chunk |
| `index.py` | Embeds with `BAAI/bge-small-en-v1.5` (normalised, query prefix) and publishes `$AGRIINTEL_DATA_ROOT/index/<index_id>/{chunks.parquet, embeddings.npy, meta.json}`. `index_id` hashes chunk content and model, so an existing directory is reused (the embedding cache) |
| `search.py` | `KnowledgeIndex.search(query, knowledge_as_of, categories, k, mode)`: eligible chunks are selected first, then BM25 and cosine rankings (top 50 each) are fused with reciprocal rank (constant 60); a company named in the question limits eligibility to its documents (`entity_filter`); at most 3 chunks per document |
| `build.py` | `python -m rag.build` builds the real index |

**Date rule:** a document dated after `knowledge_as_of` is never eligible. An undated document is eligible only from the date its copy was retrieved (`undated="strict"`, default); `"allow"` is the old behaviour, for live use. BM25 is built over eligible chunks only.

**Current build** (this machine): `idx_1360bcb78f03`, 2,065 chunks, 27 documents, 384 dimensions, 4,855,692 bytes, 62 s, peak RSS about 730 MB.

**Verify:** `.venv/bin/python -m pytest tests/rag -q` (31 tests; invented `fixture_*` data with an offline embedder, plus real-corpus tests).

**Evaluation:** [docs/rag/RETRIEVAL_EVALUATION.md](../docs/rag/RETRIEVAL_EVALUATION.md). **Abstention:** deliberately not a score threshold in `search()` (scores overlap). Full state: [handover](../docs/handover/RAG_MCP_AGENTS_HANDOVER.md).
