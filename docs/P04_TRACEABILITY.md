# Independent P0.4 traceability

[Original register](TRACEABILITY.md) · [Verification](P04_VERIFICATION.md) · [Ingestion](P04_RETRIEVAL.md) · [Safety](P04_GUARDRAILS.md). This review supersedes implementation-only claims within P0.4. All earlier requirements remain mandatory.

| Handover requirement | Independent finding |
|---|---|
| R-01 Curated public corpus with metadata (README 8.2, 13) | A-01 C6 · 27 raw digests verified, eight undated, six bounded periods |
| R-02 Parsing and chunking | A-01 · Hold for table flattening, XBRL and page ambiguity |
| R-03 Embeddings and vector search | A-01 · Normalized vectors, 120 section chunks over limit |
| R-04 Keyword and hybrid retrieval | A-01 · Working. Section advantage unproven |
| R-05 Date and source filters, historical safety (13; G-13; C6) | A-01 C6 · Strict date checks passed. V21 invents date |
| R-06 Retrieval evaluation (21.1) | A-02 · Six arms measured. Token grid open |
| R-07 Source classes and synthetic-policy labelling | A-06 · Disclaimers present. V27 accepts official policy |
| R-08 Treat retrieved text as untrusted | A-06 · Blocked by V24/E04 |
| R-09 Competitive intelligence (4, 13; G-12) | A-07 · CMP-01 retrieves litigation |
| R-10 Market and geographic signals (4, A-08) | A-08 · GEO-01 wrong grain, MKT-01 incomplete |
| R-11 Genuine MCP server and client (14) | A-03 C5 · Eight real stdio tools |
| R-12 The full tool set (14; ADR 0004) | A-03 · Four original and three governed tools absent |
| R-13 External MCP client interoperability (14, P1) | A-04 · Python SDK parity. Other clients untested |
| R-14 Three-agent workflow and routes (12) | A-05 C7 · Graph runs. I3/I8/C05 fail |
| R-15 Typed state and traceability (12) | A-05 · Typed events. Persistent replay and request binding open |
| R-16 Evidence classes and provenance (12; G-16) | A-06 C3 · Null passage versions and I5 fallback omission |
| R-17 Numeric and citation validation; bounded retries | A-06 · E01 bounded. V07–14 semantic failures |
| R-18 Abstention and safety | A-06 · Blocked. Zero appropriate abstentions on eight original cases |
| R-19 Reliability of tool calls | A-03 · Six calls recovered. E03 propagates error |
| R-20 Playbook ACT-01 to ACT-10 (16) | A-09 C10 · ACT-03 and ACT-10 implemented. A02 and ledger fail. Eight missing |
| R-21 Live model with labelled fallback (23) | A-10 · Cached generation and labelled fallback. E02 retains advice |
| R-22 Charts (15, my part) | C8 · 722 plotted values match. I6 period and SHAP semantics open |
| R-23 Latency, tokens, cost, cache (9.3, 21.3) | A-11 · Local timing and cached costs. Cache SLA and deadline alignment open |
| R-24 50-question Copilot benchmark (21.2) | A-12 · 50 references and fallback outcomes. Live run open |
| R-25 136-question answerability (A-14, A2-DQ7) | A-14 · 136 static mappings. Execution open |
| R-26 Single-agent comparison and optional judge (21.4) | A-13 · Rubric frozen. No authorized human pairs or baseline comparison |
| R-27 Follow-up tasks on `main` | DQ · See below |

A2-DQ1 strict undated exclusion exercised. A2-DQ2 filings present but aligned competitor releases missing. A2-DQ3 vintages, DQ4 regional observations, DQ5 G-16 and scenario evidence, DQ6 governed tools and DQ7 full execution remain open. C0–2 and C4/4.1 limited to the isolated pair. C8 holds on periods and attribution. C9 holds on conditional approval.

## Twelve use cases and remaining scope

Dealer risk has one supported investigation with unsafe ranking generalization. Demand lacks a wrapper. Inventory lacks requested aggregation. Replacement, precision cross-sell, aftermarket, win-back and geographic opportunities lack governed query coverage. Market and competitor excerpts are incomplete. Pricing and finance lack a scenario wrapper. Next-best action fails prerequisites and approval enforcement. See the per-ID [50 references](../evaluation/p04/answers_v1.json) and [136 tool mappings](../evaluation/p04/audit.json). Both DQ-17 rows below follow the original register. Original statuses and dependencies remain there. These dispositions do not reapprove other gates.

| ID | Requirement | Review scope |
|---|---|---|
| D-02, D-05–D-07, P-01 | Frozen seed-42 v2 warehouse and ten sealed marts. Approved React dashboard connects sales, dealer attainment, inventory and territory/product scopes. | Frozen upstream dependency |
| M-01, M-02, M-06, M-07 | Provisional dealer risk/revenue and territory-family demand. Signed SHAP and separate projected shortfall and ordering score. | ML limitations retained |
| M-03, M-04 | Parts-only growth. Replacement and win-back are review-only, PTx is compatibility only. | ML limitations retained |
| M-09 | Reviewed bounded pricing and financing service wired to React. | ML limitations retained |
| P-02, P-11, O-03, O-04 | Browser verification covers local charts, drill-down, CSV, responsiveness, provenance and error recovery. | Baseline retained. Live agent integration pending |
| P-03–P-06 | React decision and outcome controls use isolated SQLite. Automated fixture tests exercise state changes and persistence. | Baseline retained. Live agent integration pending |
| D-01 | Synthetic generator, dev scale (8.1) | Frozen upstream dependency |
| D-02 | Interview dataset, about 1.8M rows (8.1) | Frozen upstream dependency |
| D-03 | Independent validation and leakage checks (8.3, 21.1) | Frozen upstream dependency |
| D-04 | Public market data and documents (8.2) | Frozen upstream dependency |
| D-05 | Bronze, Silver, Gold, lineage and partitions (8.3) | Frozen upstream dependency |
| D-06 | DuckDB warehouse, versioned snapshots (8.3, 20) | Frozen upstream dependency |
| D-07 | Shared metrics service (9.1, 9.2) | Frozen upstream dependency |
| D-08 | Shared cache, warming, hit rate (9.3) | Frozen upstream dependency |
| D-09 | Optional stress mode, five million records (8.1, 25) | Frozen upstream dependency |
| M-01 | Dealer target-miss model vs logistic baseline, calibration (10) | ML limitations retained |
| M-02 | Demand and dealer revenue forecasts vs seasonal naive, with intervals (10) | ML limitations retained |
| M-03 | Replacement and aftermarket propensity (10) | ML limitations retained |
| M-04 | Precision agriculture cross-sell and win-back (10) | ML limitations retained |
| M-05 | Anomaly detection (10) | ML limitations retained |
| M-06 | SHAP explanations (10) | ML limitations retained |
| M-07 | Risk gate and impact ranking (11) | ML limitations retained |
| M-08 | Trade candidates and optimization (14, 16) | ML limitations retained |
| M-09 | Scenario simulation: pricing, financing (4, 14) | ML limitations retained |
| M-10 | Robustness across simulation seeds (10) | ML limitations retained |
| P-01 | Commercial Command Center, works without the LLM (5) | Baseline retained. Live agent integration pending |
| P-02 | Chart engine, all eight chart types (15) | Baseline retained. Live agent integration pending |
| P-03 | Copilot workspace with live charts and trace (5, 15) | Held by conditional ledger probe |
| P-04 | Decision & Impact Center (5) | Held by conditional ledger probe |
| P-05 | Human decisions and state machine (17) | Held by conditional ledger probe |
| P-06 | Outcomes and controlled feedback (18) | Held by conditional ledger probe |
| P-07 | Historical replay (18, 19) | Baseline retained. Live agent integration pending |
| P-08 | Morning briefing and monitoring (19) | Baseline retained. Live agent integration pending |
| P-09 | Alerts: deduplication, escalation, history (19) | Baseline retained. Live agent integration pending |
| P-10 | Slack notifications (19) | Baseline retained. Live agent integration pending |
| P-11 | Chart and data export (15) | Baseline retained. Live agent integration pending |
| O-01 | Hosted deployment and durable storage (20) | Operational acceptance pending |
| O-02 | GitHub Actions CI (20, 23) | Operational acceptance pending |
| O-03 | Reliability: restart, failure and stale-data tests (20, 21.3) | Operational acceptance pending |
| O-04 | Performance benchmarks, cold and warm (9.3, 21.3) | Operational acceptance pending |
| O-05 | Makefile and clean-install test (24.4) | Operational acceptance pending |
| O-06 | Five-minute demonstration (6, 27) | Operational acceptance pending |
| O-07 | Intervention simulator with no-action baseline (18, 25) | Operational acceptance pending |
| O-08 | Reviewed feedback-based ranking (18, 25) | Operational acceptance pending |
| O-09 | Documentation protocol, ADRs, insights (CLAUDE.md) | Operational acceptance pending |
| DQ-01 | Dataset inventory: tables, keys, grains, coverage, sizes, partitions | Upstream audit retained. See A2-DQ |
| DQ-02 | Generation methodology and assumption register | Upstream audit retained. See A2-DQ |
| DQ-03 | Missingness report and missing-data policies | Upstream audit retained. See A2-DQ |
| DQ-04 | Structural validation and reconciliation, dev and interview on three seeds each | Upstream audit retained. See A2-DQ |
| DQ-05 | Statistical realism profile and charts | Upstream audit retained. See A2-DQ |
| DQ-06 | Target-miss investigation | Upstream audit retained. See A2-DQ |
| DQ-07 | Realism fixes without tuning for ML (G-01, G-03 to G-07, G-09, G-14, G-17, G-23) | Upstream audit retained. See A2-DQ |
| DQ-17 | Implemented schema v2 for remaining data requirements | Upstream audit retained. See A2-DQ |
| DQ-18 | Strict final data-contract-v2 readiness gate | Upstream audit retained. See A2-DQ |
| DQ-19 | Generator 2.0 independent final candidate review | Upstream audit retained. See A2-DQ |
| DQ-20 | Independent ML evaluation protocol | Upstream audit retained. See A2-DQ |
| DQ-21 | Remaining eight commercial question gaps | Upstream audit retained. See A2-DQ |
| ML-01 | P0.3 Pushed implementation review | Prior independent decision retained |
| ML-02 | Product launch chronology | Prior independent decision retained |
| ML-03 | Artifact integrity | Prior independent decision retained |
| ML-04 | Mart reuse and finite scenarios | Prior independent decision retained |
| DQ-08 | Commercial question coverage matrix, 136 questions | Upstream audit retained. See A2-DQ |
| DQ-09 | ML suitability per model: samples, balance, maturity | Upstream audit retained. See A2-DQ |
| DQ-10 | Public source inventory and point-in-time fitness | Upstream audit retained. See A2-DQ |
| DQ-11 | Robustness scenarios S1 to S8 with fixed pass criteria | Upstream audit retained. See A2-DQ |
| DQ-12 | Evidence states in every answer: missing, scenario, stale, unsupported | Upstream audit retained. See A2-DQ |
| DQ-13 | Leakage: truncate the synthetic macro table at `as_of` | Upstream audit retained. See A2-DQ |
| DQ-14 | Governed query and growth-opportunity tools (G-21) | Upstream audit retained. See A2-DQ |
| DQ-15 | Public release dates, vintages and regional series (G-24) | Upstream audit retained. See A2-DQ |
| DQ-16 | Readiness by dimension for all 136 questions | Upstream audit retained. See A2-DQ |
| DQ-17 | Forward-in-time CRM pipeline (retrospective generation confirmed in code, I-07) | Upstream audit retained. See A2-DQ |
