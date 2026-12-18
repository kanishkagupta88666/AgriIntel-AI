# rag/: hybrid retrieval over the public document corpus
Contract: C6 in [docs/architecture/INTERFACE_CONTRACTS.md](../../docs/architecture/INTERFACE_CONTRACTS.md). Data: **real public documents** (`source_kind=public`), never simulated records.

| File | Responsibility |
|---|---|
| `corpus.py` | Reads `data/manifests/public_documents.csv` and the cached text. `published_on=None` when the source states no date (8 of 27) |
| `chunking.py` | `section_chunks` (used by the index): 250-word windows, 40-word overlap, never crossing a detected heading (SEC item/part, all capitals or title case); later windows of a section start with its title. `chunk_document` (plain windows) is kept for comparison. `[page n]` markers kept as `page`, short lines repeated 3+ times dropped. Chunk ID `<doc_id>#<seq>`, so IDs differ from earlier indexes |
| `index.py` | Embeds with `BAAI/bge-small-en-v1.5` (normalised, query prefix) and publishes `$AGRIINTEL_DATA_ROOT/index/<index_id>/{chunks.parquet, embeddings.npy, meta.json}`. `index_id` hashes chunk content and model, so an existing directory is reused (the embedding cache) |
| `search.py` | `KnowledgeIndex.search(query, knowledge_as_of, categories, k, mode)`: eligible chunks are selected first, then BM25 and cosine rankings (top 50 each) are fused with reciprocal rank (constant 60); a company named in the question limits eligibility to its documents (`entity_filter`); at most 3 chunks per document |
| `build.py` | `PYTHONPATH=src python -m rag.build` builds the real index |

**Date rule:** a document dated after `knowledge_as_of` is never eligible. An undated document is eligible only from the date its copy was retrieved (`undated="strict"`, default); `"allow"` is the old behaviour, for live use. BM25 is built over eligible chunks only.

**Build:** `PYTHONPATH=src python -m rag.build` publishes under `$AGRIINTEL_DATA_ROOT/index/`; counts are in [the evaluation](../../docs/rag/RETRIEVAL_EVALUATION.md).

**Verify:** `.venv/bin/python -m pytest tests/rag -q` (33 tests). Compare alternatives: `PYTHONPATH=src python -m evaluation.retrieval_compare`.

**Evaluation:** [docs/rag/RETRIEVAL_EVALUATION.md](../../docs/rag/RETRIEVAL_EVALUATION.md). **Abstention:** deliberately not a score threshold in `search()` (scores overlap). Full state: [handover](../../docs/handover/RAG_MCP_AGENTS_HANDOVER.md).

## P0.4 remediation

Chunks are capped at 480 model tokens with no overlap (`TOKEN_CAP`, `TOKEN_OVERLAP`); chosen by `PYTHONPATH=src python -m evaluation.chunk_ablation`. `meta.json` records the recipe, token counts, source checksums and embedding digest; `load()` refuses an index whose text, vectors, identity or directory name disagree. Passages carry `index_id` and `source_version`. Older indexes without text digests are checked with the legacy formula; `idx_d0a3b968a3e3` (no `retrieved_on`) is refused. Table and page-span fidelity is not verified.
