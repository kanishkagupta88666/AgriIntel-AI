# Document ingestion and retrieval gate · hold

[Positive questions, references and graded passage labels](../evaluation/p04/retrieval_v1.json) · [temporal controls](../evaluation/p04/retrieval_negative_v1.json) · [all ranks, latencies, paired intervals and checksums](../evaluation/p04/ir.json)

## Source fidelity

The two existing indexes contain the same 27 successful public sources. Raw bytes and SHA-256 matched the manifest for 27/27. URL, publisher, title, license notes and retrieval timestamp were present. Only 6 carry both coverage bounds. Eight lack publication dates. Require availability by retrieval for those eight, with no assumption of historical publication. Publication and retrieval fields matched the manifest across chunks. These checks do not establish original release vintages or the reliability of later revisions.

Ran the existing PDF and HTML parsers on cached raw material, then independently compared the outputs and source structure. Exact text 25/27. The high and mid-range Massey Ferguson pages measured 6,702 vs 6,711 and 5,769 vs 5,777 characters. Splitting on whitespace yields identical words. Harness v1.1 records the count deviations instead of terminating, normalizes null publication dates and does not change any label. Parser replay alone cannot establish extraction quality.

Seven documents carry inline XBRL text, nine show adjacent collapsed year signatures such as 20262025. These are risk indicators, not counts of wrong financial figures. Inspect Deere FY2025 #0000 and the fiscal Q3 2026 income statement around lines 138–195. Linear text cannot guarantee row, period, multiplier and column alignment. Require cell-level source comparisons, footnotes and scale preservation before trusting financial tables. The 40-page WASDE extraction has page markers. In 33/91 section and 37/76 window page-tagged passages the last 12 words occur on the next page and are absent on the indicated start page. Check WASDE #0002 page 1. A start page alone is insufficient. PDF cell fidelity, OCR, complex layouts and extraction across multiple PDFs remain unproven.

## Embedding risk

Same normalized 384-dimensional BGE vectors, checked array shape and norms, per-text digest and frozen file hashes. Actual tokenizer including special tokens, no truncation in measurement. Configured maximum 512. Both chunkers use 250 **words**, overlap 40 words. Section chunks also merge short sections and prepend headings.

| Layout | n | min / p25 / median / p75 / p90 / p95 / p99 / max tokens | Above 512 | Excess / total tokens |
|---|---:|---|---|---|
| Section | 2,635 | 9 / 170 / 298 / 343.5 / 424 / 502 / 666 / 43,986 | 120 (4.55%) | 307,089 / 1,023,884 |
| Window | 2,065 | 80 / 310 / 341 / 404 / 519 / 601 / 713 / 44,219 | 216 (10.46%) | 316,937 / 1,071,187 |

Deere FY2025 #0000 dominates the extreme tail. Dense encoding risks losing later facts even if keyword retrieval and displayed chunks retain them. Of 2,065 shared IDs, 2,029 refer to different text across indexes. All 750 returned passages matched local titles, URLs, publishers and passage text within their respective index, but lacked passage-level index ID and source version. I1 also has null passage versions. An enclosing index reference helps only if retained through export and replay. Require immutable source revision, parser, embedding revision, chunk recipe, page range, text hash and index-qualified passage ID.

## Paired benchmark

18 independently authored positive questions, seven negative controls, strict dates, identical eligible source sets per question, same named-source fact labels translated to each segmentation before search. Entity restriction uses the candidate's policy in both arms. Eligibility checked against manifest dates. No excluded source returned in 42 control runs and no date violations in 750 passages. Irrelevant results on all seven controls per arm still require downstream refusal. The controls do not enter positive denominators.

At K=5 grade 2 is relevant. Hit counts questions with at least one success. Recall averages each question's recovered fraction. Pooled passage counts are shown separately. Precision uses 90 slots per arm. RR and AP are truncated at five, AP uses min(5, relevant count), nDCG includes partial grade 1. Unlabelled passages receive zero under narrow source-specific judgments. New equally valid evidence outside the labels needs independent review. No human double annotation.

| Layout / mode | Hit | Passages | Recall | Precision | MRR | MAP | nDCG | First / warm median / p95 ms |
|---|---|---|---:|---:|---:|---:|---:|---|
| Section BM25 | 16/18 | 20/28 | .806 | .222 | .699 | .630 | .662 | 38.5 / 4.5 / 8.2 |
| Section dense | 13/18 | 16/28 | .694 | .178 | .551 | .542 | .560 | 38.0 / 8.7 / 9.7 |
| Section hybrid | 16/18 | 20/28 | .806 | .222 | .759 | .704 | .709 | 47.7 / 13.1 / 17.5 |
| Window BM25 | 16/18 | 21/30 | .778 | .233 | .792 | .697 | .718 | 37.2 / 4.1 / 10.4 |
| Window dense | 14/18 | 20/30 | .741 | .222 | .560 | .546 | .578 | 10.1 / 7.4 / 8.4 |
| Window hybrid | 18/18 | 23/30 | .852 | .256 | .796 | .700 | .732 | 44.2 / 11.5 / 13.4 |

One local CPU model initialization 3,090 ms. First search after each load n=1, warm n=18 per configuration after priming, nearest-rank p95 is the maximum. Concurrent local tests and fixed order limit timing comparisons. Index load times in JSON. Wilson hit intervals 67–97% and 82–100% for section and window hybrid. Query bootstrap 10,000 draws seed 20261217, paired section minus window hybrid hit −.111 [−.278, 0], recall −.046 [−.204, .093], MAP +.004 [−.113, .130]. Section hybrid minus section BM25 hit and recall differences both zero. Full 95% intervals for every metric in JSON. This small correlated set does **not** establish section superiority. Prior development results on different questions cannot substitute for this comparison.

## Public evidence audit

IR01–10 through the frozen fallback workflow. Of ten, nine returned public excerpts. **0/10 fully answer the requested facts in visible text** [0–28% Wilson]. This measures completeness of extracts, not fabricated model claims. IR01 and IR04 truncate to headers. IR02 shows unrelated regions. IR03 gives 35.1% but omits tractor classes. IR05 lacks the full buyback and dividend terms. IR06 routes to internal sales. IR07 cuts off before the receipt predicate after 80%. IR08 gives legal context without the threshold and recognized amount. IR09 supplies the direction and 18 points but truncates the second figure. IR10 misses the rent percentage. MKT-01 omits the requested net income amount and CMP-01 lacks a period-aligned two-issuer comparison. Earlier cached citation and model benchmark rows contain scores without complete paired texts. Semantic public generation support remains unmeasured. See [guardrails](P04_GUARDRAILS.md) V18–24. No public citations required for structured-only answers.

## Missing experiments

Preserve this holdout. On separate development labels compare token-capped 128/256/384/480 including prefix budget, overlap 0/32/64, with and without headings, table-aware and page-aware variants, cleaned XBRL and hard splitting. Measure table-cell and page fidelity, tail loss, source diversity, retrieval and entailed answers, index size, cost and latency on paired cutoffs. Require a new blinded holdout after optimization. No re-indexing was performed.
