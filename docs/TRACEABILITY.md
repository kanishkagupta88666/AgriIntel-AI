# Requirement traceability matrix
Covers all of README v2.0. **Every row is mandatory.** The gate (P0.x, P1, P2) sets the order of work, not whether it gets done. Owner of this file: integration lead. Agents report changes in their session reports, and the lead updates the row at integration.

**Status vocabulary.** Independently verified refers only to the named component. Implemented means working code or documentation. Provisional means limited use. Blocked requires the stated dependency or gate. Pending means unfinished. No row authorizes release. A1 owns Data/ML, A2 owns agentic AI and A3 owns product.

Updated 2026-12-16. [Data evidence](handover/DATA_ENGINEERING_HANDOVER.md) · [ML evidence](handover/ML_ENGINEERING_HANDOVER.md) · [Verification session](sessions/2026-12-16_data_ml_consolidation.md). Independent gate remains closed at 7721325. Historical audit evidence remains in Git.

## Data platform
| ID | Requirement (README section) | Gate | Owner | Source | Status and evidence | Blocker |
|---|---|---|---|---|---|---|
| D-01 | Synthetic generator, dev scale (8.1) | P0.2 | A1 | `pipelines/synthetic/` | Independently verified — dev profiles and seeded fixtures | See scope in status |
| D-02 | Interview dataset, about 1.8M rows (8.1) | P0.2 | A1 | `config/generation/interview.json` | Independently verified — 1a.2 active, 2.0 primary 3,214,774 rows for ML only | See scope in status |
| D-03 | Independent validation and leakage checks (8.3, 21.1) | P0.2 | Lead | `validation/` | Independently verified — strict v2 and temporal checks, 6c8e7ed | See scope in status |
| D-04 | Public market data and documents (8.2) | P0.2 | A2 | `pipelines/public_data/`, `data/manifests/` | Provisional — public manifests available, missing sources and vintage limits | USDA NASS API key absent; one source paywalled |
| D-05 | Bronze, Silver, Gold, lineage and partitions (8.3) | P0.2 | A1 | `pipelines/gold/`, `database/` | Implemented — logical Silver, 26 Parquet tables, ten marts, no disk partitioning needed at this scale | See scope in status |
| D-06 | DuckDB warehouse, versioned snapshots (8.3, 20) | P0.2 | A1 | `pipelines/gold/publish.py` | Implemented — immutable warehouses. Mart reuse guard 5972952 awaits independent retest | See scope in status |
| D-07 | Shared metrics service (9.1, 9.2) | P0.2 | A1 | `services/metrics.py` | Implemented — synthetic sales, dealer and inventory measures checked against SQL | See scope in status |
| D-08 | Shared cache, warming, hit rate (9.3) | P0.5, tuned P1 | A1 | `services/cache.py` | Implemented — versioned bounded cache, warming and timings. Application tuning pending | See scope in status |
| D-09 | Optional stress mode, five million records (8.1, 25) | P2 | A1 | *config* | Pending — optional 5M stress profile | D-02 |

## Models and ranking
| ID | Requirement | Gate | Owner | Source | Status and evidence | Blocker |
|---|---|---|---|---|---|---|
| M-01 | Dealer target-miss model vs logistic baseline, calibration (10) | P0.3 | A1 | [ML handover](handover/ML_ENGINEERING_HANDOVER.md) | Provisional — retained logistic C=1, replay matched. Calibration varies by year | Independent gate and intended-use limits |
| M-02 | Demand and dealer revenue forecasts vs seasonal naive, with intervals (10) | P0.3 | A1 | [ML handover](handover/ML_ENGINEERING_HANDOVER.md) | Provisional — absolute-error revenue and Poisson demand. Intervals under-cover | Independent gate and intended-use limits |
| M-03 | Replacement and aftermarket propensity (10) | P0.6 | A1 | [ML handover](handover/ML_ENGINEERING_HANDOVER.md) | Provisional — replacement review only, parts ranking only. Service propensity blocked | Independent gate and intended-use limits |
| M-04 | Precision agriculture cross-sell and win-back (10) | P0.6 | A1 | [ML handover](handover/ML_ENGINEERING_HANDOVER.md) | Provisional — PTx compatibility only, separate historical win-back review | Independent gate and intended-use limits |
| M-05 | Anomaly detection (10) | P0.7 | A1 | [ML handover](handover/ML_ENGINEERING_HANDOVER.md) | Provisional — S7 monitor only, budgets exceeded | Independent gate and intended-use limits |
| M-06 | SHAP explanations (10) | P0.3 | A1 | [ML handover](handover/ML_ENGINEERING_HANDOVER.md) | Implemented — additive explanations for available predictions, abstention preserved | Independent gate and intended-use limits |
| M-07 | Risk gate and impact ranking (11) | P0.3 | A1 | [ML handover](handover/ML_ENGINEERING_HANDOVER.md) | Provisional — expected shortfall orders reviews, projected gap is USD | Independent gate and intended-use limits |
| M-08 | Trade candidates and optimization (14, 16) | P0.6 | A1 | [ML handover](handover/ML_ENGINEERING_HANDOVER.md) | Provisional — 140 independently checked proposals, consent required | Independent gate and intended-use limits |
| M-09 | Scenario simulation: pricing, financing (4, 14) | P0.6 | A1 | [ML handover](handover/ML_ENGINEERING_HANDOVER.md) | Implemented — finite bounds at 5972952, gate retest pending | Independent gate and intended-use limits |
| M-10 | Robustness across simulation seeds (10) | P0.8 | A1 | [ML handover](handover/ML_ENGINEERING_HANDOVER.md) | Provisional — inspected seed and scenario checks. No generalization guarantee | Independent gate and intended-use limits |

## Agentic AI
| ID | Requirement | Gate | Owner | Source | Status and evidence | Blocker |
|---|---|---|---|---|---|---|
| A-01 | Hybrid RAG with date filters and citations (13) | P0.4 | A2 | *`rag/`* | Blocked — public corpus preparation only. Gate closed | None |
| A-02 | Retrieval evaluation: BM25, vector, hybrid (21.1) | P0.4 | A2 | *`evaluation/`* | Pending — downstream implementation and acceptance | A-01 |
| A-03 | MCP server and client, 11 tools (14) | P0.4 to P0.6 | A2 | *`mcp_server/`* | Blocked — typed service inputs only. Original 11 plus ADR 0004 extensions pending | D-07 for metric tools |
| A-04 | External MCP client interoperability (14) | P1 | A2 | *`mcp_server/`* | Pending — downstream implementation and acceptance | A-03 |
| A-05 | Three-agent LangGraph workflow and routes (12) | P0.4 | A2 | *`agents/`* | Blocked — agent state types only | A-03 |
| A-06 | Evidence classes and deterministic validator (12) | P0.4 | A2 | *`agents/`* | Provisional — evidence types and build checks implemented, answer validator pending | A-05 |
| A-07 | Competitive intelligence (4, 13) | P0.6 | A2 | *`rag/`* | Blocked — missing competitive sources | A-01; no Deere or CNH documents in the corpus (G-12) |
| A-08 | Market, demand and geographic signals (4) | P0.6 | A2 with A1 | *`rag/`*, *`services/`* | Provisional — synthetic territory summary only, public integration blocked | A-01, D-07 |
| A-09 | Playbook ACT-01 to ACT-10 and feasibility (16) | P0.4 two, P0.6 all | A2 | *`config/playbook.json`* | Pending — downstream implementation and acceptance | ACT-01 needs M-08 |
| A-10 | Live Gemini answers, labelled fallback (23) | P0.4 | A2 | `scripts/gemini_smoke.py` | Provisional — historical smoke test only, no accepted live answer flow | Latency unproven |
| A-11 | Latency, tokens, cost and cache measurements (21.3) | P0.8 | A2 | *`evaluation/`* | Pending — downstream implementation and acceptance | A-05 |
| A-12 | 50-question Copilot benchmark (21.2) | P0.8 | A2 | *`evaluation/`* | Pending — downstream implementation and acceptance | A-05 |
| A-13 | Single-agent comparison and optional LLM judge (21.4) | P0.8 | A2 | *`evaluation/`* | Pending — downstream implementation and acceptance | A-12 |

## Product and operations
| ID | Requirement | Gate | Owner | Source | Status and evidence | Blocker |
|---|---|---|---|---|---|---|
| P-01 | Commercial Command Center, works without the LLM (5) | P0.5 | A3 | *`app.py`*, *`ui/`* | Pending — downstream implementation and acceptance | D-07 for real numbers |
| P-02 | Chart engine, all eight chart types (15) | P0.4 first, P0.5 all | A3 | *`ui/charts.py`* | Pending — downstream implementation and acceptance | None |
| P-03 | Copilot workspace with live charts and trace (5, 15) | P0.5 | A3 | *`ui/`* | Pending — downstream implementation and acceptance | A-05 |
| P-04 | Decision & Impact Center (5) | P0.6 | A3 | *`ui/`* | Pending — downstream implementation and acceptance | P-05 |
| P-05 | Human decisions and state machine (17) | P0.4 first, P0.6 all | A3 | *`services/ops_store.py`* | Pending — downstream implementation and acceptance | None |
| P-06 | Outcomes and controlled feedback (18) | P0.6 | A3 | *`services/ops_store.py`* | Pending — downstream implementation and acceptance | P-05 |
| P-07 | Historical replay (18, 19) | P1 | A3 with A1 | *`automation/`* | Pending — downstream implementation and acceptance | D-06 |
| P-08 | Morning briefing and monitoring (19) | P0.7 | A3 | *`automation/`* | Pending — downstream implementation and acceptance | M-07, A-05 |
| P-09 | Alerts: deduplication, escalation, history (19) | P0.7 | A3 | *`automation/`* | Pending — downstream implementation and acceptance | P-08 |
| P-10 | Slack notifications (19) | P0.7 code, P1 live | A3 | *`automation/`* | Pending — downstream implementation and acceptance | **Project lead:** test workspace and webhook |
| P-11 | Chart and data export (15) | P0.5 | A3 | *`ui/`* | Pending — downstream implementation and acceptance | P-02 |
| O-01 | Hosted deployment and durable storage (20) | P1 | Lead | *to decide* | Pending — downstream implementation and acceptance | **Project lead:** provider and budget |
| O-02 | GitHub Actions CI (20, 23) | P0.8 | Lead | *`.github/workflows/`* | Pending — downstream implementation and acceptance | Linux lock file |
| O-03 | Reliability: restart, failure and stale-data tests (20, 21.3) | P0.8 | All | *`tests/e2e/`* | Pending — component integrity tests exist, end-to-end failures untested | P-01 |
| O-04 | Performance benchmarks, cold and warm (9.3, 21.3) | P0.8, P1 | All | *`evaluation/`* | Provisional — local query measurements only | D-06 |
| O-05 | Makefile and clean-install test (24.4) | P0.8 | Lead | *`Makefile`* | Pending — lock exists, Makefile and end-to-end clean installation incomplete | None |
| O-06 | Five-minute demonstration (6, 27) | P0.8 | Lead | *demo snapshot* | Pending — downstream implementation and acceptance | P0.4 to P0.7 |
| O-07 | Intervention simulator with no-action baseline (18, 25) | P2 | A1 | *`models/`* | Pending — downstream implementation and acceptance | M-09 |
| O-08 | Reviewed feedback-based ranking (18, 25) | P2 | A1 with A3 | *`services/`* | Pending — downstream implementation and acceptance | P-06 |
| O-09 | Documentation protocol, ADRs, insights (CLAUDE.md) | Every session | All | `docs/` | Implemented — session reports, decisions, insights and handover | None |

## Data quality and answerability (added 2026-12-15)
Details, gap IDs (G-xx) and pass criteria: [DATA_QUALITY_AUDIT.md](DATA_QUALITY_AUDIT.md) sections 11 and 12; questions: [DATA_QUESTION_COVERAGE.md](DATA_QUESTION_COVERAGE.md).

| ID | Requirement | Gate | Owner | Source | Status and evidence | Blocker |
|---|---|---|---|---|---|---|
| DQ-01 | Dataset inventory: tables, keys, grains, coverage, sizes, partitions | P0.2 | Lead | `docs/DATA_QUALITY_AUDIT.md` 1 | Independently verified — v2 inventory and dictionary | See scope in status |
| DQ-02 | Generation methodology and assumption register | P0.2 | Lead, A1 maintains | Audit 2 | Implemented — simulation assumptions documented, external benchmarks unavailable | See scope in status |
| DQ-03 | Missingness report and missing-data policies | P0.2 | Lead | Audit 3, `validation/dataset_audit.py` | Implemented — missingness policies and explicit availability states | See scope in status |
| DQ-04 | Structural validation and reconciliation, dev and interview on three seeds each | P0.2 | Lead | Audit 4, `validation/reconcile.py` | Independently verified — strict and financial reconciliation across three interview seeds | See scope in status |
| DQ-05 | Statistical realism profile and charts | P0.3 | A1 (charts), Lead (audit) | [Data handover](handover/DATA_ENGINEERING_HANDOVER.md) | Implemented — profile, charts and realism checks in package evidence | See scope in status |
| DQ-06 | Target-miss investigation | P0.3 | Lead, A1 acts | Audit 5.1 | Independently verified — macro regime versus prior-window plans | See scope in status |
| DQ-07 | Realism fixes without tuning for ML (G-01, G-03 to G-07, G-09, G-14, G-17, G-23) | P0.6 | A1 | [Data handover](handover/DATA_ENGINEERING_HANDOVER.md) | Implemented — generator 2.0 extensions and realism mitigations | See scope in status |
| DQ-17 | Implemented schema v2 for remaining data requirements | P0.6 | Lead | `validation/schema.py`, `contracts/models.py`, `docs/DATA_SCHEMA_V2.md` | Implemented — forward CRM and schema v2 both present | See scope in status |
| DQ-18 | Strict final data-contract-v2 readiness gate | P0.6 | Lead | `validation/run.py`, `validation/checks.py` | Independently verified — strict-v2 enforcement | See scope in status |
| DQ-19 | Generator 2.0 independent final candidate review | P0.2 | Lead | `data/candidates/schema-v2/`, strict validation and reconciliation | Independently verified — data approved for ML development only | See scope in status |
| DQ-08 | Commercial question coverage matrix, 136 questions | P0.4 | Lead, A2 benchmark | [Data handover](handover/DATA_ENGINEERING_HANDOVER.md) | Implemented — 136 questions classified at data level | See scope in status |
| DQ-09 | ML suitability per model: samples, balance, maturity | P0.3 | A1 | [Data handover](handover/DATA_ENGINEERING_HANDOVER.md) | Implemented — label readiness and frozen split counts. Model use remains restricted | See scope in status |
| DQ-10 | Public source inventory and point-in-time fitness | P0.4 | A2, Lead reviews | Audit 8 | Provisional — source inventory available, vintage and regional fitness incomplete | A2 |
| DQ-11 | Robustness scenarios S1 to S8 with fixed pass criteria | P0.8 | A1 builds, Lead validates | [Data handover](handover/DATA_ENGINEERING_HANDOVER.md) | Provisional — S1–4 and S6–8 structural evidence, S5 pending and S7 monitor only | See scope in status |
| DQ-12 | Evidence states in every answer: missing, scenario, stale, unsupported | P0.4 contract, P0.5 UI | Lead, then A1, A2, A3 | `contracts/models.py` | Provisional — service and contract states present, downstream propagation pending | See scope in status |
| DQ-13 | Leakage: truncate the synthetic macro table at `as_of` | P0.3 | Lead | `validation/leakage.py` | Independently verified — temporal invariance and macro truncation | See scope in status |
| DQ-14 | Governed query and growth-opportunity tools (G-21) | P0.6 | A2 with A1, A3 | *`mcp_server/`* | Pending — ADR 0004 agreed, tools outstanding | A2-DQ6 |
| DQ-15 | Public release dates, vintages and regional series (G-24) | P0.6 | A2 | `pipelines/public_data/` | Blocked — source availability and historical release evidence incomplete | Project lead: FRED and NASS API keys if needed |
| DQ-16 | Readiness by dimension for all 136 questions | P0.8 | A2 benchmark, Lead numeric checks | [Data handover](handover/DATA_ENGINEERING_HANDOVER.md) | Provisional — data matrix complete, application verification pending | A2-DQ7 |
| DQ-17 | Forward-in-time CRM pipeline (I-07, legacy duplicate ID) | P0.6 | A1 (Claude, Data) | `pipelines/synthetic/generate.py` | Implemented — forward CRM and schema v2 both present | See scope in status |

## The twelve commercial capabilities (README section 4)
| Capability | Rows |
|---|---|
| Dealer sales risk | M-01, M-06, M-07 |
| Demand forecasting | M-02 |
| Inventory intelligence | D-07, M-08 |
| Equipment replacement | M-03 |
| Precision agriculture cross-sell | M-04 |
| Parts and service | M-03 |
| Customer win-back | M-04 |
| Geographic opportunities | A-08 |
| Market risk and research | A-01, A-08 |
| Competitive intelligence | A-07 |
| Pricing and financing scenarios | M-09 |
| Next-best action | A-09, P-04 to P-06 |
