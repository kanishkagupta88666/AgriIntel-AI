# Data readiness report (gate before further ML)

Status: **IN PROGRESS, not approved.** Owner: Agent 1 (Data and ML). Independent verification: lead / Copilot (pending). Generator `1a.4`. All data is SYNTHETIC unless a row says public. Nothing here activates a dataset or model.

## 1. Executive summary
- Three interview-scale builds of generator 1a.4 (seeds 42, 7, 2026) pass the unchanged validator (208 pass, 0 fail, 0 warn, 2 skip each) and `validation.reconcile` (`passed: true`).
- The CRM is generated forward with latent outcomes and expiry. Pipeline is informative (69% of next-quarter sales are already in open pipeline at a quarter-end origin) because cycle times are 74 days; this follows from the design and has **no cited industry benchmark** (assumption).
- Four of the eight realism deficiencies are fixed or configurable (CRM paths G-05, macro configuration G-14, expiry, forward CRM). **Seven gaps need new tables or columns that the lead owns (`validation/schema.py`, `contracts/`)**: see `docs/plans/2026-12-15_data-readiness-schema-requests.md`. They are blocked, not done.
- Not approved: the gate's definition of done is **not met** (see section 14).

## 2. Requirement-level status (G-01 to G-23, A1-DQ tasks)
| ID | Requirement | Status | Evidence |
|---|---|---|---|
| A1-DQ0 | services.predictions circular import | **Verified** | `tests/services/test_imports.py`, commit `6b8991c` |
| A1-DQ1 | Missing/undefined/stale states in metric service (G-16 adoption) | **Not started** | next task |
| A1-DQ4 / G-14 | Macro path, noise and shock overlays in config; default reproduces built-in path | **Verified** (tests); scenarios S1, S2, S8 not yet built | `test_macro_path_is_configurable...` |
| G-05 / DQ11 (CRM) | Forward-created opportunities, variable paths, expiry | **Verified** on 3 seeds | `artifacts/evaluation/data_audit/crm_profile_1a4.json` |
| G-01 | Engagement events | **Blocked**: needs a `crm_activity` table in schema | schema requests, item 1 |
| G-03 | Replacement hazard | **Not done** (no schema change needed) | DQ7 |
| G-04 | Purchase cycle and churn | **Not done** | DQ8 |
| G-06 | Financing terms | **Blocked**: needs terms columns or table | item 3 |
| G-07 | PTx uptake dependence | **Not done** | DQ9 |
| G-09 | Cost tables | **Blocked**: new tables | item 4 |
| G-17 | Allocation and orders | **Blocked**: new tables | item 5 |
| G-15 | Product launch dates | **Blocked**: `product.launched_on` column | item 6 |
| G-23 | Supply constraint too weak | **Not done** | DQ12 |
| R1, R2 | Utilisation variability, service vs age | **Not done** | DQ5, DQ6 |
| G-10, G-16, G-20, G-21, G-22 | Lead-owned | **Verified by lead** per audit | audit section 6 |
| G-11 to G-13, G-18, G-19 | Public data, RAG, decisions | Other owners / **Not started** | |

## 3. CRM lifecycle (1a.4, interview scale, three seeds)
| Measure | Seed 42 | Seed 7 | Seed 2026 |
|---|---|---|---|
| Opportunities | 156,567 | 155,780 | 156,641 |
| Final stage lost / won / still open | 66.7% / 26.9% / 6.4% | 66.1% / 27.3% / 6.6% | 66.6% / 27.0% / 6.4% |
| Days to won, p5 / p50 / p95 | 28 / 74 / 165 | 28 / 73 / 164 | 28 / 74 / 165 |
| Days to lost, p5 / p50 / p95 | 26 / 134 / 367 | 26 / 134 / 366 | 26 / 134 / 367 |
| Open more than 180 days at history end | 26.1% | 26.6% | 27.7% |
| Next-quarter sales already in open pipeline at origin (mean of quarter ends) | 69.2% | 68.5% | 68.9% |
| Open at origin that are won within a quarter | 13.1% | 13.2% | 13.1% |
Version 1a.3 left 87% of opportunities open for over 180 days (nothing expired); 1a.4 expires stalled opportunities after 120 to 400 days. All values are generator design assumptions, not industry facts. Open items: quoted vs purchased product (the CRM product is overwritten at close when a different unit is sold; an original-product column is requested), no expected-close field (requested), 26% of opportunities remain open for over 180 days at history end because many were created in the last year (censoring) plus long expiry.

## 4. Models re-evaluated on 1a.4 (scratch root, not published)
Test 960 rows, prevalence 44.2%: logistic PR-AUC 0.745 (0.661 to 0.810), ROC-AUC 0.760; XGBoost 0.702; trailing-attainment rule 0.596; seasonal naive 0.428. Seed-7 holdout: PR-AUC 0.712 against 0.424 prevalence. Revenue WAPE 0.224 (seed 42 test), 0.233 (seed 7) vs seasonal naive 0.343 / 0.322. Validation ablation: all features 0.851, no pipeline 0.781. **These move with each generator change; they are evidence of the pipeline, not of real-world skill, and the active 1a.2 models stay provisional.**

## 5. Not yet done in this gate (honest list)
Table-by-table dictionary and diagrams; structural checks beyond the validator (empty strings, infinity); independent SQL reconciliation beyond `validation.reconcile`; full statistical profiling with charts; public-data audit (FRED/NASS credentials not checked); label-readiness table for nine ML tasks; eight robustness scenarios (S3 only was run by the lead); 136-question coverage verification; query-latency measurements; Copilot verification; publication.

## 14. Publication recommendation
**Do not publish or activate.** The candidate is incomplete (G-01, G-03, G-04, G-06, G-07, G-09, G-17 open) and unverified by Copilot.
