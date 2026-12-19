# Requirement traceability matrix

## Consolidated release · 18 December 2026

The [release checks](../sessions/2026-12-18_codex_integrate-final-demo_release.md) and [hosted browser results](../sessions/2026-12-18_codex_integrate-final-demo_r4.md) supersede older implementation status for the demo. The per-phase tables below preserve the [original scope and numbered requirements](https://github.com/kanishkagupta88666/AgriIntel-AI/blob/c78c98f139e4acbaa52ccf5a977b2f74f8eaf9cc/README.md) and their original evidence.

| Requirements | Current demo implementation | Remaining limits |
|---|---|---|
| D-01–D-07, M-01–M-09 | [Approved synthetic S42 runtime](../ml/ML_READINESS_INDEPENDENT.md), scoped marts and model results | No external commercial validation |
| A-01–A-13 | In-tree RAG, 15 MCP tools, three LangGraph roles, optional free-project Gemini, bounded retries and validation | Public context cannot establish dealer-level causes |
| P-01–P-07 | React dashboard, session-aware chat, live activity, simulated decisions and outcomes | Temporary anonymous sessions, no real execution |
| P-08–P-10, O-01 | Azure deployment, private storage, usage caps and scheduled briefing. First scheduled delivery confirmed 18 December 2026 | No individual alerts are enabled |

### Closure status · 19 December 2026

The tables further down record what was true at each phase, so some rows still say Missing or pending. This table replaces the status of those rows. Evidence labels are defined in the [final handover](../handover/FINAL_PROJECT_HANDOVER.md).

| IDs | Final status | What remains |
|---|---|---|
| D-05, D-07 | Delivered. Ten marts and the full service layer are in use. Storage has no physical partitions, by design | None |
| D-08 | Delivered as version-aware caches in services and the dashboard | No hit-rate target was measured |
| D-09 | Not built (optional stress data) | Future work |
| M-02, M-07 | Delivered. Demand forecast and provisional ranking are served | Intervals cover less than 80% |
| M-03, M-04 | Delivered as review lists for replacement, parts and win-back. PTx shows compatibility only | Service propensity unsupported |
| M-05 | Delivered, monitor-only | Low precision |
| M-08, M-09 | Delivered as proposals and bounded scenarios | Economics and elasticities are assumed |
| M-10 | Delivered for seeds 7 and 2026 | None |
| A-01 to A-03, A-05, A-06, A-09 | Delivered with 15 tools, three agents and ten actions | Independent retest of corrections |
| A-04 | A separate SDK client exercised eight tools on an earlier revision (independent) | All 15 tools with an outside client |
| A-07, A-08 | Delivered from dated public filings and reports | National data only, no conflict detection |
| A-10, A-11 | Delivered with Gemini and a labelled fallback. Hosted timings are single runs | No percentile or long-run cost |
| A-12 | Benchmark scored 0 of 50 on an earlier revision without a model | Rerun on the deployed release |
| A-13 | Single-agent baseline and judge code exist | No human labels, so no judge agreement |
| P-01 to P-06, P-11 | Delivered in React | Accessibility audit, production identity |
| P-07 | Dealer replay and cutoff-aware ledger tested | Independent model replay |
| P-08, P-10 | Delivered. Scheduled Slack briefing confirmed | None for the demo |
| P-09 | Delivered in the app | Slack alerts off by choice |
| O-01 | Delivered on Azure | Production resilience |
| O-02 | Workflow exists behind the `FREE_CI_ENABLED` switch | No CI run recorded |
| O-03, O-04 | Restart, failure and stale-page cases tested. Timings recorded | Load test |
| O-05 | Restore rehearsed from fresh clones, reusing environments | Clean install on another machine |
| O-06 | Ten journeys exercised | Timed independent rehearsal |
| O-07, O-08 | Not built | Future work |
| DQ-07, DQ-17 | Closed by generator 2.0 | None |
| DQ-08, DQ-16 | Matrix written, not executed | 136-question run |
| DQ-15 | Not completed | Release dates and regional series |

## Historical phase reports

**P0.3 · 16 December 2026 · APPROVED FOR RAG AND MCP INTEGRATION — SUBJECT TO DOCUMENTED CAPABILITY LIMITATIONS.** [Independent decision](../ml/ML_READINESS_INDEPENDENT.md) · [Verification and isolated preview](../sessions/2026-12-16_independent-ml-closure.md). Runtime 5972952 with s42-v2-a3ef88e10f7e only. Shared 1a.2 remains active. No production or activation approval. Earlier entries are historical.
Covers all of README v2.0. **Every row is mandatory.** The gate (P0.x, P1, P2) sets the order of work, not whether it gets done. Owner of this file: integration lead. Agents report changes in their session reports, and the lead updates the row at integration.

**Status:** Verified · Partial · Missing · Blocked. Paths in *italics* don't exist yet. Owners: A1 Data and ML, A2 Agentic AI, A3 Product, Lead.

## Historical acceptance records

17 December 2026. The approved React and v2 preview evidence below applies to the isolated checkpoint. Historical evidence and all original requirements remain in the matrix.

| Original requirement IDs | Isolated preview evidence | Remaining acceptance |
|---|---|---|
| D-02, D-05–D-07, P-01 | Frozen seed-42 v2 warehouse and ten sealed marts. Approved React dashboard connects sales, dealer attainment, inventory and territory/product scopes. | Shared publication and downstream compatibility |
| M-01, M-02, M-06, M-07 | Provisional dealer risk/revenue and territory-family demand. Signed SHAP and separate projected shortfall and ordering score. | Production validation and monitoring. Dealer-family prediction is rejected. |
| M-03, M-04 | Parts-only growth. Replacement and win-back are review-only, PTx is compatibility only. | Broader qualified growth, service propensity and outreach evaluation |
| M-09 | Reviewed bounded pricing and financing service wired to React. | Business calibration of assumed elasticities |
| P-02, P-11, O-03, O-04 | Browser verification covers local charts, drill-down, CSV, responsiveness, provenance and error recovery. | Wider accessibility, load and deployment evaluation |
| P-03–P-06 | React decision and outcome controls use isolated SQLite. The integrated v2 trial exercised evidence-backed proposals, credential checks, history, outcomes and feedback. | Independent safety checks, enterprise identity and mature outcome review |


## Integrated product update · 17 December 2026

[Timing, tests and evidence](../sessions/2026-12-17_codex_integrate-final-demo_application.md) · [Version pins and controls](../handover/FINAL_DEMO.md). The effective implementation includes the pinned external checkouts. These observations apply to the local synthetic preview only. All original gate assignments and remaining requirements stand.

| Requirement | Product integration evidence | Outstanding |
| --- | --- | --- |
| A-01–A-02, A-07–A-08, A-12–A-13 | Reused the existing private index and cited public excerpt. Preserved the independent evaluation assets. | Independent retrieval, temporal, entailment and coverage review. Separate model judge pending authorization. |
| A-03–A-06, A-09–A-11 | Real stdio tools, three roles, conditional routing, ten action assessments, validation, deterministic timing and cancellation. | Independent containment and interoperability, model-enabled evaluation and cost checks. |
| P-01–P-03, P-11 | Dashboard first without agents, then both Copilot surfaces, eight chart semantics, scoped data, provenance, CSV, mobile and browser recovery. | Wider accessibility, export and coverage checks. |
| P-04–P-07 | Simulated manager and finance events, recheck, rejection, assignment, completion, outcome, feedback and audit. | Independent safety, production identity and historical evaluation. |
| P-08–P-10, O-01–O-06 | Hourly loop, daily brief, 28 deduplicated alerts, Slack transport double, loopback, sample protections, timings and ten journeys. | Scheduled delivery confirmation, CI budget, resilience, clean install and timed independent walkthrough. |
| O-07–O-09 | Retained non-causal warnings, pending-review feedback and handover. | No intervention effect claim or learned ranking. |

## Data platform
| ID | Requirement (README section) | Gate | Owner | Source | Status and evidence | Blocker |
|---|---|---|---|---|---|---|
| D-01 | Synthetic generator, dev scale (8.1) | P0.2 | A1 | `pipelines/synthetic/` | Verified: generator 1a.2 passes the unchanged validator on seeds 42, 7 and 2026, regenerated independently by the lead; seed 42 reproducible byte for byte | None |
| D-02 | Interview dataset, about 1.8M rows (8.1) | P0.2 | A1 | `config/generation/interview.json` | Verified: `syn-interview-s42-v1a.2-00e438b8bd`, 1,717,914 rows (no padding to the planning figure), published read-only and active. The lead regenerated seeds 42, 7 and 2026: validator exit 0 on each; the warehouse equals the seed-42 rebuild in every row. Also 208/0 after G-22 and every reconciliation identity on all three seeds (audit section 4) | None |
| D-03 | Independent validation and leakage checks (8.3, 21.1) | P0.2 | Lead | `validation/` | Verified: 106 validator tests; run on dev. Leakage checks on fixtures only | None |
| D-04 | Public market data and documents (8.2) | P0.2 | A2 | `pipelines/public_data/`, `data/manifests/` | Verified: 6 of 6 tests with the files present | USDA NASS API key absent; one source paywalled |
| D-05 | Bronze, Silver, Gold, lineage and partitions (8.3) | P0.2 | A1 | `pipelines/gold/`, `database/` | Partial: Bronze, public Silver, and a Gold DuckDB snapshot of the Bronze tables. No marts or physical partitions yet | Marts (Agent 1) |
| D-06 | DuckDB warehouse, versioned snapshots (8.3, 20) | P0.2 | A1 | `pipelines/gold/publish.py` | Verified: dev snapshot `syn-dev-s42-v1a.2-7ed5833cc9` published read-only; equals the lead's independent build row for row; 276,683 rows, 8.7 MB, 1.3 s | `active.json` has no way to record Agent 2's `index_id` (contract gap, lead) |
| D-07 | Shared metrics service (9.1, 9.2) | P0.2 | A1 | `services/metrics.py` | Partial: sales, dealer performance and inventory health verified against the lead's independent SQL on the dev snapshot. Risk, explanation, ranking and the P0.5 to P0.6 functions are missing | Models (M-01, M-02) |
| D-08 | Shared cache, warming, hit rate (9.3) | P0.5, tuned P1 | A1 | *`services/cache.py`* | Missing | D-07 |
| D-09 | Optional stress mode, five million records (8.1, 25) | P2 | A1 | *config* | Missing | D-02 |

## Models and ranking
| ID | Requirement | Gate | Owner | Source | Status and evidence | Blocker |
|---|---|---|---|---|---|---|
| M-01 | Dealer target-miss model vs logistic baseline, calibration (10) | P0.3 | A1 | `models/risk.py` | Verified on synthetic data: logistic chosen on validation; test PR-AUC 0.816, ROC-AUC 0.843 (960 rows), reproduced by the lead from independent SQL labels. Upper bound: the generator's CRM pipeline foresees 63% of next-quarter sales | Generator pipeline realism (I-07) |
| M-02 | Demand and dealer revenue forecasts vs seasonal naive, with intervals (10) | P0.3 | A1 | `models/revenue.py` | Partial: dealer revenue XGBoost, test WAPE 0.190 vs seasonal naive 0.328, 80% interval coverage 0.774. Demand by territory and family not built | Demand forecast |
| M-03 | Replacement and aftermarket propensity (10) | P0.6 | A1 | *`models/`* | Missing | D-02; data gaps G-03 (replacement not fleet-driven), R2 (service ignores age) |
| M-04 | Precision agriculture cross-sell and win-back (10) | P0.6 | A1 | *`models/`* | Missing | D-02; data gaps G-04 (no purchase cycle), G-07 (PTx uptake constant) |
| M-05 | Anomaly detection (10) | P0.7 | A1 | *`models/`* | Missing | D-07 |
| M-06 | SHAP explanations (10) | P0.3 | A1 | `models/explain.py` | Verified: logistic attributions add up to the margin (lead: max error 9e-15); XGBoost 1.7e-6 (agent) | None |
| M-07 | Risk gate and impact ranking (11) | P0.3 | A1 | `services/predictions.py` | Partial: `rank_risks` ordered by projected shortfall = max(target − forecast, 0), verified on 10 rows. Importing `services.predictions` before `services.metrics` fails (circular import) | Import fix (Agent 1) |
| M-08 | Trade candidates and optimization (14, 16) | P0.6 | A1 | *`models/`* | Missing | D-01: realistic transfers |
| M-09 | Scenario simulation: pricing, financing (4, 14) | P0.6 | A1 | *`models/`* | Missing | M-02 |
| M-10 | Robustness across simulation seeds (10) | P0.8 | A1 | *`evaluation/`* | Missing | M-01 |

## Agentic AI
| ID | Requirement | Gate | Owner | Source | Status and evidence | Blocker |
|---|---|---|---|---|---|---|
| A-01 | Hybrid RAG with date filters and citations (13) | P0.4 | A2 | *`rag/`* | Connected 27-document public index via pinned search_knowledge | Independent retrieval and citation review |
| A-02 | Retrieval evaluation: BM25, vector, hybrid (21.1) | P0.4 | A2 | *`evaluation/`* | Existing backend experiments and frozen labels retained | Independent comparisons pending |
| A-03 | MCP server and client, 11 tools (14) | P0.4 to P0.6 | A2 | *`mcp_server/`* | 15 real tools through pinned MCP client and server | Independent acceptance pending |
| A-04 | External MCP client interoperability (14) | P1 | A2 | *`mcp_server/`* | Missing | A-03 |
| A-05 | Three-agent LangGraph workflow and routes (12) | P0.4 | A2 | *`agents/`* | Three roles in D0015 investigation, data-only and document routes also exercised | Independent gate pending |
| A-06 | Evidence classes and deterministic validator (12) | P0.4 | A2 | *`agents/`* | Typed evidence, validator and fail-closed review tested | Semantic and adversarial review |
| A-07 | Competitive intelligence (4, 13) | P0.6 | A2 | *`rag/`* | Pinned corpus includes Deere and CNH filings | Coverage and claim assessment pending |
| A-08 | Market, demand and geographic signals (4) | P0.6 | A2 with A1 | *`rag/`*, *`services/`* | Scoped demand, territory comparisons and dated excerpts | Broader signal coverage |
| A-09 | Playbook ACT-01 to ACT-10 and feasibility (16) | P0.4 two, P0.6 all | A2 | *`config/playbook.json`* | Ten assessments on D0015, fresh authorized feasibility checks | External consents and absent prerequisites |
| A-10 | Live Gemini answers, labelled fallback (23) | P0.4 | A2 | `scripts/gemini_smoke.py` | Deterministic mode labelled, live generation off | Authorized free model and verification |
| A-11 | Latency, tokens, cost and cache measurements (21.3) | P0.8 | A2 | *`evaluation/`* | Measured cold and warm deterministic timings | Representative live measurements pending |
| A-12 | 50-question Copilot benchmark (21.2) | P0.8 | A2 | *`evaluation/`* | Preserved 50-question benchmark | Independent rerun pending |
| A-13 | Single-agent comparison and optional LLM judge (21.4) | P0.8 | A2 | *`evaluation/`* | Missing | A-12 |

## Product and operations
| ID | Requirement | Gate | Owner | Source | Status and evidence | Blocker |
|---|---|---|---|---|---|---|
| P-01 | Commercial Command Center, works without the LLM (5) | P0.5 | A3 | `app.py`, `ui/` | Ten destinations, dealer drill-down, independent fixture SQL and five viewport checks in tests/e2e/test_design.py | Recheck published build |
| P-02 | Chart engine, all eight chart types (15) | P0.4 first, P0.5 all | A3 | `ui/charts.py` | Eight ChartSpec branches, semantic controls and reviewed CRM stage counts | Broader chart and fallback coverage |
| P-03 | Copilot workspace with live charts and trace (5, 15) | P0.5 | A3 | `ui/` | Embedded and full Copilot share live calls, trace summaries and session history | Independent review |
| P-04 | Decision & Impact Center (5) | P0.6 | A3 | `ui/` | Trial queue, authenticated assignment, outcome and feedback history | Production identity |
| P-05 | Human decisions and state machine (17) | P0.4 first, P0.6 all | A3 | `services/ops_store.py` | Transactional receipt checks, credential-backed resolution and fresh MCP evaluation | Independent safety review |
| P-06 | Outcomes and controlled feedback (18) | P0.6 | A3 | `services/ops_store.py` | Measured outcomes and pending-review feedback tested | No automatic retraining |
| P-07 | Historical replay (18, 19) | P1 | A3 with A1 | `automation/` | Dealer replay in Chromium and cutoff-aware decision ledger tested | Independent historical model replay pending |
| P-08 | Morning briefing and monitoring (19) | P0.7 | A3 | `automation/` | Hourly entry point and daily observation brief tested | Host scheduling and live investigations |
| P-09 | Alerts: deduplication, escalation, history (19) | P0.7 | A3 | `automation/` | Local alerts, escalation and delivery ledger tested | Measured recovery tested, external delivery pending |
| P-10 | Slack notifications (19) | P0.7 code, P1 live | A3 | `automation/` | At-most-once dispatch tested with transport doubles | Authorized test workspace and webhook |
| P-11 | Chart and data export (15) | P0.5 | A3 | `ui/` | CSV download verified in Chromium, Plotly HTML generated | CRM result pending |
| O-01 | Hosted deployment and durable storage (20) | P1 | Lead | [Azure Container Apps and private storage](../sessions/2026-12-18_codex_integrate-final-demo_r4.md) | Hosted demo verified | Production resilience remains outside the demo |
| O-02 | GitHub Actions CI (20, 23) | P0.8 | Lead | *`.github/workflows/`* | Gated private sample workflow exists | Manual budget control and CI run |
| O-03 | Reliability: restart, failure and stale-data tests (20, 21.3) | P0.8 | All | *`tests/e2e/`* | Missing | P-01 |
| O-04 | Performance benchmarks, cold and warm (9.3, 21.3) | P0.8, P1 | All | *`evaluation/`* | Cold and warm Mac observations in session report | Load study pending |
| O-05 | Makefile and clean-install test (24.4) | P0.8 | Lead | *`Makefile`* | Partial: lock file install verified | None |
| O-06 | Five-minute demonstration (6, 27) | P0.8 | Lead | *demo snapshot* | Ten local journeys exercised | Timed independent rehearsal |
| O-07 | Intervention simulator with no-action baseline (18, 25) | P2 | A1 | *`models/`* | Missing | M-09 |
| O-08 | Reviewed feedback-based ranking (18, 25) | P2 | A1 with A3 | *`services/`* | Missing | P-06 |
| O-09 | Documentation protocol, ADRs, insights (CLAUDE.md) | Every session | All | `docs/` | Verified for lead sessions to date | None |

## Data quality and answerability (added 2026-12-15)
Details, gap IDs (G-xx) and pass criteria: [DATA_QUALITY_AUDIT.md](../data/DATA_QUALITY_AUDIT.md) sections 11 and 12; questions: [DATA_QUESTION_COVERAGE.md](../data/DATA_QUESTION_COVERAGE.md).

| ID | Requirement | Gate | Owner | Source | Status and evidence | Blocker |
|---|---|---|---|---|---|---|
| DQ-01 | Dataset inventory: tables, keys, grains, coverage, sizes, partitions | P0.2 | Lead | `docs/data/DATA_QUALITY_AUDIT.md` 1 | Verified for dev (3 seeds) and the lead's interview scratch build | Gold not yet inventoried (G-20) |
| DQ-02 | Generation methodology and assumption register | P0.2 | Lead, A1 maintains | Audit 2 | Partial: written from `generate.py` 1a.2; no parameter has a cited benchmark | G-08 |
| DQ-03 | Missingness report and missing-data policies | P0.2 | Lead | Audit 3, `validation/dataset_audit.py` | Verified: no unplanned nulls, empties, duplicate keys or orphans; policies defined | Policies not yet enforced in services (A1, A2, A3) |
| DQ-04 | Structural validation and reconciliation, dev and interview on three seeds each | P0.2 | Lead | Audit 4, `validation/reconcile.py` | Verified for generator 1a.4: 208/0/2 on three independent interview seeds and reconciliation passes. Direct structural and SQL checks find no empty strings, duplicate retail serials or missing CRM products. | Publication blocked by realism gaps; 1a.4 is not activated |
| DQ-05 | Statistical realism profile and charts | P0.3 | A1 (charts), Lead (audit) | Audit 5 | Partial: measured; charts not produced (Q-01) | None |
| DQ-06 | Target-miss investigation | P0.3 | Lead, A1 acts | Audit 5.1 | Verified: regime shift explained by the scripted macro path and target rule; persists on all builds | M-11 |
| DQ-07 | Realism fixes without tuning for ML (G-01, G-03 to G-07, G-09, G-14, G-17, G-23) | P0.6 | A1 | `pipelines/synthetic/` | Partial on 1a.4: forward CRM, expiry and configurable macro shocks are present; G-01, G-03, G-04, G-06, G-07, G-09, G-15, G-17 and G-23 remain open | Publication and affected models stay blocked |
| DQ-17 | Implemented schema v2 for remaining data requirements | P0.6 | Lead | `validation/schema.py`, `contracts/models.py`, `docs/data/DATA_SCHEMA_V2.md` | Implemented and tested: G-01, G-05, G-06, G-09, G-15 and G-17 contracts; v1 snapshots remain compatibility-readable | Claude generator population and independent final build approval remain required |
| DQ-18 | Strict final data-contract-v2 readiness gate | P0.6 | Lead | `validation/run.py`, `validation/checks.py` | Implemented: `--strict-v2` requires manifest schema, all mandatory tables and populated capability fields | Final independent candidate approval remains blocked |
| DQ-19 | Generator 2.0 independent final candidate review | P0.2 | Lead | `data/candidates/schema-v2/`, strict validation and reconciliation | Approved for ML development only: all three seeds structurally pass; temporal, package, SQL and determinism checks pass | S5/S7 downstream limits, public regional/benchmark/county gaps and downstream RAG/product requirements remain |
| DQ-20 | Independent ML evaluation protocol | P0.3 | Lead | `docs/ml/ML_READINESS_INDEPENDENT_PROTOCOL.md` | Prepared, P0.3 implementation reviewed, no ML approval | Complete model/calibration/commercial-use review |
| DQ-21 | Remaining eight commercial question gaps | P0.6 | Lead, A1-A3 | `docs/data/DATA_QUESTION_COVERAGE.md` | FOR-06, INV-09, CMP-02, CMP-05, GEO-04, GEO-06, NBA-04 and NBA-06 remain C status | G-05/G-08/G-12/G-19/G-11/G-18; preserve abstentions |
| ML-01 | P0.3 Pushed implementation review | P0.3 | Lead | `7416517`, `8f46391` | 312 passed, 4 skipped on P0.3; implementation evidence reviewed, ML Readiness Gate not approved | Commercial usefulness, calibration, artifact compatibility and launch safeguards remain |
| ML-02 | Product launch chronology | P0.3 | Lead, A1 | candidate SQL, P0.3 feature builders | 33,082/33,153/33,395 units predate launch across seeds; 31,384/31,453/31,680 owned-before-launch | P0.3 owned-unit filter exists; quoted-pipeline/release repair decision and negative fixtures remain |
| ML-03 | Artifact integrity | P0.3 | Lead | `scripts/verify_artifact_integrity.py` | Tamper tests prepared for package, model and compatibility metadata | Revised package/model format requires Claude coordination |
| ML-04 | Mart reuse and finite scenarios | P0.3 | Lead | `scripts/check_ml_reuse.py`, `scripts/check_ml_closure.py` | Independently passed on 5972952, sealed preview and rollback verified | Capability limits remain binding |
| DQ-08 | Commercial question coverage matrix, 136 questions | P0.4 | Lead, A2 benchmark | `docs/data/DATA_QUESTION_COVERAGE.md` | Partial: matrix written; no question answerable in-app yet | A-03, D-07 |
| DQ-09 | ML suitability per model: samples, balance, maturity | P0.3 | A1 | Audit 6 | Partial: dealer risk measured; others M-12 | Feature tables |
| DQ-10 | Public source inventory and point-in-time fitness | P0.4 | A2, Lead reviews | Audit 8 | Partial: 96% of rows lack release dates (G-11); undated documents retrievable at every as-of (G-13); no Deere or CNH documents (G-12) | A2 |
| DQ-11 | Robustness scenarios S1 to S8 with fixed pass criteria | P0.8 | A1 builds, Lead validates | Audit 9.1 | Partial: S3 run and passed (found G-23); 7 blocked | G-14, G-15, M-05, consumers |
| DQ-12 | Evidence states in every answer: missing, scenario, stale, unsupported | P0.4 contract, P0.5 UI | Lead, then A1, A2, A3 | `contracts/models.py` | Partial: contract verified (11 tests, existing IDs unchanged); adoption A1-DQ1, A2-DQ5, A3-DQ2 | PR #13 |
| DQ-13 | Leakage: truncate the synthetic macro table at `as_of` | P0.3 | Lead | `validation/leakage.py` | Verified: availability rules, table classification, regression tests; no affected feature exists yet | Features must pass truncation invariance before training (A1-DQ2) |
| DQ-14 | Governed query and growth-opportunity tools (G-21) | P0.6 | A2 with A1, A3 | *`mcp_server/`* | Decided: ADR 0004 (11 tools kept, 3 added); implementation missing | A2-DQ6 |
| DQ-15 | Public release dates, vintages and regional series (G-24) | P0.6 | A2 | `pipelines/public_data/` | Missing | Project lead: FRED and NASS API keys if needed |
| DQ-16 | Readiness by dimension for all 136 questions | P0.8 | A2 benchmark, Lead numeric checks | `docs/data/DATA_QUESTION_COVERAGE.md` | Partial: matrix written; 0 questions verified end to end | A2-DQ7 |
| DQ-17 | Forward-in-time CRM pipeline (retrospective generation confirmed in code, I-07) | P0.6 | A1 (Claude, Data) | `pipelines/synthetic/generate.py` | Missing; risk-model metrics are an upper bound until fixed | A1-DQ11 |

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
