# 2026-12-16 · Independent Final Data Readiness Gate — Generator 2.0

Session ID: final data readiness gate v2
Agent: Copilot integration lead
Branch: integrate/verified-handover
Candidate branch: feat/data-engineering
Candidate commit: ac4a02a
Exact schema handoff: 392a45c / strict successor e06ee42

## Decision

**APPROVED FOR ML DEVELOPMENT.**

This approves only the synthetic data candidate for downstream ML development. It does not activate the candidate, publish it, train an application model, start RAG work, or approve downstream public, MCP or product requirements.

## Independent candidate verification

- seed 42: syn-interview-s42-v2.0-3a0ed2a85d, 3,214,774 rows, 23,931,789 Parquet bytes
- seed 7: syn-interview-s7-v2.0-61868c870f, 3,227,556 rows, 23,852,288 Parquet bytes
- seed 2026: syn-interview-s2026-v2.0-dffae65623, 3,219,584 rows, 23,900,775 Parquet bytes
- all 26 package SHA-256 lists verified with shasum
- strict v2 validator: 312 pass, 0 fail, 0 warn, 2 optional public-data skips per seed
- reconciliation: passed for seeds 42, 7 and 2026
- scratch warehouse publication: 49,557,504 bytes; 3,214,774 rows
- temporal integrity: 0 rows after origin, nested truncation true, 0 event-history violations, feature and target labels pass
- deterministic seed-42 evidence: 26/26 table hashes identical across two candidate builds

## Integrity findings

- 25,033 CRM opportunities had an eventual purchased product different from quoted_product_id.
- Independent SQL found 0 sales before product launch, 0 financed sales missing terms, 0 costless product-cost rows, 0 overfilled orders and 0 close estimates before opportunity creation.
- Seed-42 customer purchase maximum was 75 units; the seed-7 profile reports 115.
- The concentration is a synthetic-design finding and is documented rather than tuned away.
- Nullable finance_term_months reads as Int64 with 20,471 nulls. The validator now accepts nullable whole-valued floats but rejects fractional integer values.

## Commercial and scenario findings

- Replacement, purchase cycle, PTx, utilisation, service/age and supply-allocation scenarios are structurally measurable.
- Target-miss regime shift, 68.7 to 69.1 percent forward pipeline coverage and CRM cycle lengths are synthetic assumptions, not external benchmarks.
- All eight scenario builds remain distinct: S1, S2, S3, S4, S6 and S8 have measurable data-generation responses; S5 is explicitly blocked by downstream consumers; S7 structural/reconciliation checks pass, but anomaly recall is 1/3 and precision 0.02 and require ML-stage remediation.

## Public data and coverage

- The RAG worktree has 27 public documents: 21 AGCO/USDA/product documents and 6 Deere/CNH filings.
- All 27 raw-document SHA-256 checksums match their manifest.
- Candidate public-data audit reported 21 documents because it did not include the competitor worktree; this is a stale audit inventory, not a checksum failure.
- NASS Quick Stats needs a free key; no key is configured and no key was printed.
- FRED FEDFUNDS did not require a key in this local check.
- AEM monthly history is paywalled and remains unavailable.
- National/regional public-data gaps remain downstream mandatory blockers: G-11 release dates and regional series, G-12 competitor coverage is now available in RAG but not merged through its final gate, G-19 synthetic county geography and G-08 inventory benchmark.
- The 136-question matrix remains 68 A, 44 B, 8 C, 16 D. The eight C rows are distinct data gaps or downstream functional requirements: FOR-06, INV-09, CMP-02, CMP-05, GEO-04, GEO-06, NBA-04 and NBA-06.

## Profiling

The v2 HTML report is 17.6 MB with 69 Plotly containers and 206 trace fields. Playwright was unavailable in this environment, so visual browser interaction was not claimed. Independent representative SQL counts: 2025 sales 8,066, 2026 sales 7,103, 2026-10-25 snapshot 1,475 units and 77 over 270 days.

## Tests

- data branch: 282 passed, 4 skipped
- integration branch: 257 passed, 4 skipped
- uv pip check: 140 packages compatible
- validator independence grep: no pipeline imports

## Publication

No dataset was activated or published. The private release command, with explicit project-owner approval, is:

```bash
gh release create DATASET_V2_TAG \
  /secure/release/path/SHA256SUMS \
  /secure/release/path/PACKAGE_MANIFEST.json \
  --repo kanishkagupta88666/AgriIntel-AI \
  --private --verify-tag --notes "Approved synthetic generator 2.0 candidate"
```
