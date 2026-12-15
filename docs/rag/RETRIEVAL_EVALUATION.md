# Retrieval evaluation
Run: 2026-12-15, index `idx_d0a3b968a3e3` (1,190 chunks, 21 real public documents, BGE-small), Apple-silicon laptop, CPU. Reproduce: `.venv/bin/python -m evaluation.retrieval_eval`. Raw numbers: `evaluation/results/retrieval_idx_d0a3b968a3e3.json`. Questions: `evaluation/retrieval_questions.json` (32: 25 answerable, 7 unanswerable, hand-written by the agent that built the retriever).

**Hit definition:** a passage counts only if it comes from an expected document and its text contains the answer (regex), so a hit is chunk-level. `knowledge_as_of` is 2026-10-31, except the three questions about the WASDE and Purdue October documents (2026-11-30). The per-document cap of 2 applies. MRR uses the top 10; Recall@5 the top 5.

| Method | Recall@5 (25 answerable) | MRR | Questions missed at 5 | Median latency | p95 |
|---|---:|---:|---|---:|---:|
| BM25 | 0.80 | 0.760 | q02, q07, q10, q14, q23 | 1.1 ms | 1.4 ms |
| Vector (BGE-small) | 0.72 | 0.583 | q01, q02, q03, q04, q07, q14, q23 | 9.8 ms | 11.3 ms |
| **Hybrid (RRF)** | **0.88** | **0.793** | q02, q07, q23 | 11.2 ms | 14.9 ms |

Latency is one `search()` call including query embedding: 125 calls per method (25 questions x 5 repeats) after a warm-up. The first search after loading the index took 379 ms (model warm-up). Index load: 0.2 s.

## Findings
- **Hybrid won on both metrics.** It recovers 2 questions BM25 missed (q10, q14) and 4 that vector missed (q01, q03, q04, q14). The gap to BM25 is 2 questions out of 25, so with this sample it is suggestive, not significant.
- **Vector-only is the weakest** on exact figures and quarter-specific questions (q01 to q04): five earnings releases share vocabulary, and the embedding blurs the quarter.
- **Persistent misses are real retrieval failures, not gold-set errors** (a test checks that each answer exists in a chunk). q02 ("fastest growing region"): the right chunk exists but other quarters' regional paragraphs outrank it. q07 (employees): the 10-K human-capital paragraph is outranked by neighbouring ones. q23 (Panorama): FAQ chunks of the same document outrank the intro. A reranker is the obvious next experiment; not tried.
- **Date filter:** 0 documents dated after `as_of` were returned across 32 questions x 3 methods (u04 asks about the November WASDE at 2026-10-31 and correctly gets none of it).
- **Abstention by score is not reliable.** Top cosine over eligible chunks: answerable 0.684 to 0.880, unanswerable 0.575 to 0.785. The ranges overlap. A 0.70 cosine cut would flag 3 of 7 unanswerable questions (u03, u06, u07) and wrongly flag 1 of 25 answerable (q17). Questions u01, u02, u04 and u05 retrieve plausible-looking passages (same company, similar topic) with high scores. **Consequence:** retrieval returns passages and scores; the decision to abstain belongs to the evidence validator and the answering agents, which see the passages. No score threshold is built into `search()`.

## Limitations
- 25 answerable questions, written by the implementer, from documents the implementer read: optimistic. Several questions quote the document's own wording.
- Single run, single machine; latency excludes network and generation.
- Public documents only. Simulated policy documents do not exist yet, so retrieval over them is untested.
