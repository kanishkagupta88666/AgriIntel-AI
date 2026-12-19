# RAG implementation design

> **Historical record.** This is the original design. Evaluation, validation, the MCP server and the agent workflow were built later. The deployed index uses 480-token section chunks, up to 3 passages per document and no reranker. Current state: [final handover](../handover/FINAL_PROJECT_HANDOVER.md).
Status (2026-12-15): steps 1 to 6 are implemented in `rag/` (see [rag/README.md](../../src/rag/README.md)). **Deviations from this design:** filters run before ranking (C6), dense search is exact NumPy matmul (FAISS is not in the lock file), chunks are 250-word windows with 40-word overlap. Steps 7 to 9 (citation validator, abstention threshold, evaluation) and the MCP server and LangGraph workflow are not built yet.

## Pipeline
1. **Parse**: start from `data/knowledge_base/public/<doc_id>.txt` (already extracted). Later, add simulated policy documents labeled `synthetic=true`.
2. **Chunk**: split on headings and paragraphs into chunks of about 350 tokens (BGE max is 512) with about 50 tokens of overlap. Keep `[page n]` markers from PDFs. Strip navigation boilerplate from web pages by dropping lines under 40 characters that repeat across a domain. Chunk ID = `<doc_id>#<seq>`. Store `chunks.parquet` with doc_id, chunk_id, title, publisher, category, publication_date, retrieved_utc, url, page/section, synthetic flag, text and sha256.
3. **Embed**: `BAAI/bge-small-en-v1.5` (384-dim) through sentence-transformers, L2-normalized. Queries get the BGE prefix `Represent this sentence for searching relevant passages: `. Cache embeddings keyed by chunk sha256 and the model revision.
4. **Dense index**: FAISS `IndexFlatIP` (exact cosine on normalized vectors). At an expected few thousand chunks, exact search is fast. ARCHITECTURE.md calls FAISS optional; NumPy matmul gives identical results and is the fallback if FAISS fails to install on macOS/Python 3.11.
5. **Sparse index**: BM25 (`rank_bm25` Okapi, k1=1.5, b=0.75) on lowercased, tokenized chunk text.
6. **Hybrid ranking**: reciprocal rank fusion, score = Σ 1/(60 + rank), over the dense top-50 and BM25 top-50. Metadata filters (category, publication_date ≤ knowledge_as_of) are applied **before** ranking, and BM25 statistics come from eligible chunks only. Return the top k=5, at most 2 chunks per document, so the 10-Ks (about 78% of the text) don't crowd out other sources. Optional later: a cross-encoder reranker, but only if evaluation shows a gain.
7. **Citations**: each hit returns doc_id, chunk_id, title, publisher, publication date, page/section, URL, synthetic flag and excerpt (the ARCHITECTURE retrieval contract). Answers may cite only the chunk_ids returned. A deterministic validator rejects any citation not present in the retrieval result and any numeric claim with no supporting tool result or chunk.
8. **Abstain**: if the best fused hit is below a calibrated threshold, or no hit passes the filters, return "insufficient evidence". Do not generate an answer.
9. **Evaluate**: 25–40 hand-written gold questions with expected doc/chunk IDs, including no-answer questions. Report recall@5, MRR and the abstention rate for dense-only vs BM25-only vs hybrid on the same questions.

## Generation model
- Recommended: `gemini-3.8-flash`. It is marked **Stable** on Google's public model list (ai.google.dev/gemini-api/docs/models, checked 2026-11-30). Fallback: `gemini-3.6-flash` (Stable).
- **Not verified against the API.** No `GEMINI_API_KEY` or `GOOGLE_API_KEY` is configured in this environment or this project, and the unauthenticated models endpoint returns 403. Add a key to a local `.env` (git-ignored) and run a one-call smoke test before relying on it.
- If no API key is available, return the clearly labeled deterministic evidence report (the retrieved passages plus tool results) instead of a generated answer.

## New dependencies at Phase 4 (check compatibility before installing)
sentence-transformers (with torch), faiss-cpu, rank-bm25, pyarrow, google-genai. Pin the tested versions in `requirements.txt`.
