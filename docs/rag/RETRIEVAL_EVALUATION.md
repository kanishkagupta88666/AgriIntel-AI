# Retrieval evaluation
Run: 2026-12-15, index `idx_d0a3b968a3e3` (1,190 chunks, 21 real public documents, BGE-small), Apple-silicon laptop, CPU. Reproduce: `.venv/bin/python -m evaluation.retrieval_eval`. Raw numbers: `evaluation/results/retrieval_idx_d0a3b968a3e3.json`. Questions: `evaluation/retrieval_questions.json` (32: 25 answerable, 7 unanswerable, hand-written by the agent that built the retriever).

**Hit definition:** a passage counts only if it comes from an expected document and its text contains the answer (regex), so a hit is chunk-level. `knowledge_as_of` is 2026-10-31, except the three questions about the WASDE and Purdue October documents (2026-11-30). The per-document cap of 2 applies. MRR uses the top 10; Recall@5 the top 5.

| Method | Recall@5 (25 answerable) | MRR | Questions missed at 5 | Median latency | p95 |
|---|---:|---:|---|---:|---:|
| BM25 | 0.80 | 0.760 | q02, q07, q10, q14, q23 | 1.1 ms | 1.4 ms |
| Vector (BGE-small) | 0.72 | 0.583 | q01, q02, q03, q04, q07, q14, q23 | 9.8 ms | 11.3 ms |
| **Hybrid (RRF)** | **0.88** | **0.793** | q02, q07, q23 | 11.2 ms | 14.9 ms |

Latency is one `search()` call including query embedding: 125 calls per method (25 questions x 5 repeats) after a warm-up. The first search after loading the index took 379 ms (model warm-up). Index load: 0.2 s.

## P0.4 remediation: token-bounded chunking (2026-12-17)

`python -m evaluation.chunk_ablation`, temporary indexes, development questions only (40 answerable from `retrieval_questions.json` and `heldout_questions.json`). The frozen independent set was not opened. Full output: `evaluation/results/chunk_ablation.json`.

| Split | Token cap | Overlap | Chunks | Over 512 tokens | Top 5 | MRR | MB |
|---|---:|---:|---:|---:|---:|---:|---:|
| window | none | - | 2065 | 216 | 32/40 | 0.653 | 4.9 |
| section | none | - | 2635 | 120 | 34/40 | 0.705 | 5.7 |
| window | 128 | 32 | 11674 | 0 | 32/40 | 0.628 | 20.6 |
| window | 256 | 32 | 5757 | 0 | 31/40 | 0.650 | 10.9 |
| window | 384 | 32 | 3530 | 0 | 32/40 | 0.711 | 7.3 |
| window | 480 | 32 | 3002 | 0 | 32/40 | 0.653 | 6.4 |
| section | 128 | 32 | 11196 | 0 | 29/40 | 0.644 | 19.7 |
| section | 256 | 32 | 5692 | 0 | 31/40 | 0.708 | 10.7 |
| section | 384 | 32 | 3872 | 0 | 33/40 | 0.712 | 7.7 |
| section | 480 | 32 | 3457 | 0 | 33/40 | 0.713 | 7.1 |
| section | 480 | 0 | 3411 | 0 | 33/40 | 0.713 | 7.0 |
| section | 480 | 64 | 3511 | 0 | 33/40 | 0.713 | 7.2 |
| page | 480 | 0 | 3416 | 0 | 33/40 | 0.713 | 7.0 |
| table | 480 | 0 | 3786 | 0 | 31/40 | 0.629 | 7.6 |
| hard | 480 | 0 | 2064 | 0 | 33/40 | 0.678 | 4.9 |

Read it as:
- Without a cap, 120 section chunks and 216 window chunks exceed the embedding model's 512 tokens, so about 310,000 tokens were never embedded.
- **Adopted: section split, 480 tokens, no overlap** (index `idx_43f1ae99b483`, 3,411 chunks, private roots only). Against uncapped section it finds 33/40 rather than 34/40 with slightly higher MRR. One question is within noise; the reason to cap is that every passage is now wholly embedded.
- Overlap changed nothing. Page-aware splitting was identical. The table-aware variant was worse. Plain hard splitting matched top 5 with lower MRR.
- Table rows, columns and page spans were not checked for fidelity.

## P0.4: chunking, retrieval, filtering and reranking compared (2026-12-17)

`python -m evaluation.retrieval_compare` (results: `evaluation/results/retrieval_compare.json`). Strict historical eligibility, CPU, warm index, same 27-document corpus. Dev set 1 has 25 answerable questions, dev set 2 has 15. **Both were written by the implementer and both have been used for design, so they choose between options and are not acceptance evidence.** The independent 50 and 136 questions were not opened or tuned against.

| Chunking | Method | Entity filter | Extra | Recall@5 (dev1 / dev2) | MRR (dev1 / dev2) | Median ms |
|---|---|---|---|---|---|---:|
| window | BM25 | on | | 0.80 / 0.80 | 0.760 / 0.597 | 3 |
| window | BM25 | off | | 0.80 / 0.667 | 0.760 / 0.483 | 3 |
| window | dense | on | | 0.84 / 0.533 | 0.616 / 0.380 | 7 |
| window | hybrid | on | | 0.84 / 0.733 | 0.760 / 0.546 | 9 |
| window | hybrid | off | | 0.84 / 0.600 | 0.733 / 0.469 | 9 |
| window | hybrid | on | period | 0.84 / 0.733 | 0.760 / 0.546 | 9 |
| window | hybrid | on | rerank | 0.80 / 0.733 | 0.625 / 0.552 | 512 |
| section | BM25 | on | | 0.76 / 0.667 | 0.679 / 0.517 | 3 |
| section | dense | on | | 0.80 / 0.600 | 0.624 / 0.394 | 7 |
| **section** | **hybrid** | **on** | | **0.84 / 0.867** | **0.727 / 0.682** | 9 |
| section | hybrid | off | | 0.80 / 0.600 | 0.707 / 0.481 | 9 |
| section | hybrid | on | period | 0.84 / 0.867 | 0.747 / 0.691 | 10 |
| section | hybrid | on | rerank | 0.72 / 0.800 | 0.646 / 0.622 | 431 |

No variant returned a document dated (or, if undated, retrieved) after the question's knowledge date.

**Citation support, live** (`python -m evaluation.citation_support`, `gemini-3.1-flash-lite`, top 5 passages, both dev sets, 40 answerable). 4 (window) and 7 (section) calls failed with 429 quota errors, so the comparison uses the 32 questions that succeeded under both:

| Chunking | Answer text in top 5 | Model answered | A cited chunk holds the answer | Passed validation |
|---|---:|---:|---:|---:|
| window | 25/32 | 26/32 | 23/32 | 24/32 |
| section | 28/32 | 31/32 | 28/32 | 30/32 |

"Holds the answer" is a regex match on the cited chunk; it is not a human judgement that the passage supports the sentence. One run each; paid calls cost $0.029 and $0.025.

**Adopted: section-aware chunking, BM25 + dense hybrid, entity filter.** Over both sets it finds 34 of 40 against 32 for window hybrid and window BM25. Two questions is within noise; the README also asks for section-aware chunking. Section chunking makes BM25 and, on set 1, MRR slightly worse.

**Rejected:** the cross-encoder `ms-marco-MiniLM-L-6-v2` over 30 candidates (worse or equal recall, about 50 times slower); a period filter that moves the named quarter or year first (MRR +0.02 at most, on two sets).

**Not tried:** other embedding models, other window sizes, table-aware parsing.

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

---
# Update 2026-12-15 (session 2): 27 documents, strict historical replay, held-out questions
The tables above are the **session-1 baseline** (index `idx_d0a3b968a3e3`, 21 documents) and are kept unchanged. Everything below uses index `idx_1360bcb78f03`: 27 documents, 2,065 chunks, 4,855,692 bytes, built in 62 s (peak RSS about 730 MB). Raw files: `evaluation/results/retrieval_idx_1360bcb78f03.json` and `heldout_questions_idx_1360bcb78f03.json`.

## What changed
- **Six real filings added** (public, SEC EDGAR): Deere 10-Q for the quarters ended 2026-08-02 and 2026-05-03, Deere 10-K FY2025; CNH 10-Q for the quarters ended 2026-09-30 and 2026-06-30, CNH 10-K FY2025. Periods: CNH reports calendar quarters like AGCO (directly comparable); Deere's fiscal quarters end about a month later, so figures are not period-aligned. CNH's Q3 10-Q was filed 2026-11-09, after the 2026-10-31 snapshot, so it is correctly invisible there.
- **Undated documents no longer leak into replay.** Policy `strict` (default): an undated document is eligible only from the date its copy was retrieved (all 8 were retrieved 2026-11-30). Policy `allow` is the old behaviour. Over 32 questions x 3 methods, `allow` returned **201** results from documents dated or retrieved after the question date; `strict` returned **0**. Consequence: at the 2026-10-31 snapshot the 8 Fendt, Massey Ferguson and Precision Planting pages are unavailable. **C6 (which said they stay retrievable) needs the lead's amendment.**

## Original 32 questions on the larger corpus (hybrid / BM25 / vector)
| Policy | Method | Recall@5 | MRR |
|---|---|---:|---:|
| strict | Hybrid | 0.84 | 0.733 |
| strict | BM25 | 0.80 | 0.760 |
| strict | Vector | 0.72 | 0.583 |
(Questions answerable only from undated pages are asked as of 2026-11-30 under strict.) Hybrid fell from 0.88 to 0.84 when 6 long filings joined the corpus (q14 is now missed): more near-duplicate competition.

## Held-out set (`heldout_questions.json`: 15 answerable, 8 unanswerable in 7 categories)
Written after the first set, from facts not used there, before any tuning. **Same author as the first set, so not independent.**

| Method | Recall@5 | MRR | Missed |
|---|---:|---:|---|
| BM25 | 0.667 | 0.483 | h03, h04, h05, h11, h14 |
| Vector | 0.600 | 0.382 | h01, h03, h05, h06, h10, h14 |
| Hybrid | 0.533 | 0.447 | h01, h03, h04, h05, h06, h10, h14 |

**The hybrid advantage was not reproduced.** On unseen questions BM25 alone was best and hybrid worst. Most misses are Deere and CNH questions: the three CNH and three Deere filings share vocabulary across quarters ("Agriculture's net sales were $X million" appears in every filing), so the right period is outranked. Hypotheses not yet tested: a reranker, period-aware filtering (the question's quarter against `coverage_end`), a larger candidate pool. Treat the session-1 claim "hybrid wins" as unproven.

## Still not done
Independent authorship, citation-support checks beyond number and citation validation, an abstention study with a live model across the 7 unanswerable categories, and a comparison of answer correctness (as opposed to retrieval relevance) against the 50-question Copilot benchmark.

---
# Update 2026-12-15 (session 3): why hybrid lost on the held-out questions
Diagnosis script: `python -m evaluation.retrieval_strategies` (`evaluation/results/retrieval_strategies_idx_1360bcb78f03.json`). Strategies were defined before running them. **Both question sets were seen by the implementer, so this is exploratory: nothing below is a final benchmark, and no tuning was done against the 50-question or 136-question evaluations.**

## Causes found (from the ranks of the missed questions)
1. **Company confusion.** "What were CNH's agriculture net sales in Q3 2026?" ranked AGCO and Deere chunks first: the generic words ("net sales", "third quarter 2026") outweigh the company name, and all six competitor filings share sentence patterns. The gold CNH chunk was outside the top 50 for BM25.
2. **Per-document cap of 2.** When the right document is obvious (Fendt 1000 page, WASDE), the gold chunk was often the 3rd-best chunk of that document and the cap removed it. h10 and h14 were found by BM25 and vector alone but missed after capping.
3. **Fusion constant and pool size did not matter** on the first set; a 200-candidate pool moved held-out Recall@5 from 0.533 to 0.600, k=10 changed nothing, min-max weighting and document-first selection did not help.

## Change made (default now)
- **Entity filter before ranking:** a company named in the question (alias table AGCO/Fendt/Massey Ferguson/Precision Planting/PTx, Deere, CNH/Case IH/New Holland) limits retrieval to that company's eligible documents; no company named means no restriction. Switch off with `entity_filter=False`.
- **At most 3 chunks per document** (was 2).

## Result with both changes (strict policy, index `idx_1360bcb78f03`)
| Set | Method | Recall@5 | MRR |
|---|---|---:|---:|
| Original 32 (25 answerable) | BM25 | 0.80 | 0.760 |
| | Vector | 0.84 | 0.616 |
| | Hybrid | 0.84 | 0.760 |
| Held-out (15 answerable) | BM25 | **0.80** | 0.597 |
| | Vector | 0.533 | 0.380 |
| | Hybrid | 0.733 | 0.546 |

Held-out hybrid rose from 0.533 to 0.733 and the original set did not move. **Hybrid still does not beat BM25 on the held-out set** (0.733 vs 0.80, 1 question of 15). Conclusion: no method is shown to win; the evidence for hybrid over BM25 is weak, and these corpora are keyword-friendly (exact figures, company names). The entity filter was designed after seeing the held-out failures, so its gain needs confirmation on questions written by someone else. Remaining misses: h05 (Q2 CNH sentence outranked by other Q2 chunks), h14, h06, h01.
