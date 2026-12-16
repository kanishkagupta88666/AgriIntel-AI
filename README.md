# AgriIntel AI

### Agentic Commercial Decision Intelligence for Agricultural Equipment Sales

**AGCO-focused independent engineering prototype · US agricultural territories · Synthetic commercial data + public market intelligence**

> Every morning, identify which dealers need attention, quantify the potential commercial impact, investigate the evidence, recommend feasible actions, and let a sales manager decide. Then track what happened and use the feedback to improve future prioritization.

`ML` · `Hybrid RAG` · `MCP` · `LangGraph` · `SQL` · `Interactive Visualization` · `Scheduled Intelligence` · `Human-in-the-Loop`

> **Project status (2026-12-13):** the architecture is confirmed and the foundations are merged to `main`: a synthetic data generator, an independent validator, a public document corpus, shared typed contracts and one verified dependency set. **This is a development baseline, not release-ready.** Since 2026-12-15 the dev dataset passes independent validation on three seeds; an initial [data-quality and answerability audit](docs/DATA_QUALITY_AUDIT.md) lists the realism gaps that remain. There is no warehouse, trained model, search index, MCP server, agent workflow, dashboard or Slack integration yet. Three development sessions are ready to start. This README defines the full agreed system (revision 2, 2026-12-05), and all of it is mandatory; targets below are not results. See [Implementation status](#implementation-status-2026-12-13) and the [traceability matrix](docs/TRACEABILITY.md).

### Implementation status (2026-12-13)

| Capability | Status | Evidence |
| --- | --- | --- |
| Synthetic data generator, dev scale | Implemented and verified: build `syn-dev-s42-v1a.2-7ed5833cc9` passes the independent validator (189 pass, 0 fail) on seeds 42, 7 and 2026; 208 pass, 0 fail after the validator added upgrade and macro-table checks (G-22). Transfers rebalance stock with a holding period, `days_at_dealer` exists, engine hours rise per unit, targets reach January 2027 | `pipelines/synthetic/`; 148 tests, see Session 1 report. The strict `xfail` on engine hours now reports XPASS; the lead removes the marker |
| Synthetic data, interview scale | Implemented and verified: build `syn-interview-s42-v1a.2-00e438b8bd`, 1,717,914 rows, 13.75 MB Parquet, published as the active snapshot 2026-12-15. Seeds 42, 7 and 2026 pass the independent validator (189 checks at publication; 208 after G-22) and every financial, ownership and ledger reconciliation (`validation/reconcile.py`) | `pipelines/synthetic/`, `artifacts/validation/syn-interview-s42-v1a.2-00e438b8bd.json`, [audit](docs/DATA_QUALITY_AUDIT.md) section 4 |
| Synthetic data schema v2 handoff | Contract implemented by Copilot (`data-contract-v2`, `docs/DATA_SCHEMA_V2.md`) and now **populated by generator 2.0**: crm_activity, crm_close_estimate, crm_opportunity.quoted_product_id, financing_offer with executed terms on retail_sale, product_cost, dealer_cost_assumption, allocation_window, dealer_order and product.launched_on. All are optional in the validator, but the final candidate is required to populate every one (a test asserts it) | [data schema v2](docs/DATA_SCHEMA_V2.md), `pipelines/synthetic/extensions.py`, `tests/synthetic/test_schema_v2.py` |
| Generator 2.0 interview candidate | Approved for ML development only after independent strict-v2 verification: seeds 42, 7 and 2026 pass 312 checks, 0 failures, reconciliation and temporal integrity; package checksums and determinism pass. No activation, publication or model training occurred. Downstream RAG, public vintage and product requirements remain separate blockers. | `ac4a02a`, [independent final gate](docs/sessions/2026-12-16_integration-lead_integrate-verified-handover_final-data-readiness-gate-v2.md), [partition and lineage](docs/DATA_PARTITIONS_AND_LINEAGE.md) |
| Generator 2.0 final candidate (schema v2) | **Implemented; independently approved for ML development (6c8e7ed).** Interview seeds 42, 7 and 2026 (build ids `syn-interview-s42-v2.0-3a0ed2a85d`, `s7-v2.0-61868c870f`, `s2026-v2.0-dffae65623`): 26 tables, 3.21 to 3.23 million rows, 23.9 MB Parquet each, 13 s to generate, about 1.07 GB peak memory; the unchanged validator passes 294 checks with 0 failures and `validation.reconcile` passes on all three; seed 42 rebuilt twice gives identical SHA-256 for every table; truncation, event-history and label-window checks pass; the eight robustness scenarios run (S5 needs the consuming services). Local package with checksums at `$AGRIINTEL_DATA_ROOT/candidates/schema-v2/`. **Not published, not activated, `active.json` unchanged (still the provisional 1a.2 build)** | [readiness report](docs/DATA_READINESS_REPORT.md), [data dictionary](docs/DATA_DICTIONARY.md), `artifacts/validation/*v2.0*`, `artifacts/evaluation/` |
| Data quality, realism and question coverage | Initial audit: inventory, missingness, realism, target-miss cause, 21 data gaps with owners, 136 commercial questions with answerability status. No question is answerable in the app yet | [DATA_QUALITY_AUDIT.md](docs/DATA_QUALITY_AUDIT.md), [DATA_QUESTION_COVERAGE.md](docs/DATA_QUESTION_COVERAGE.md), `validation/dataset_audit.py` |
| Independent data validator and leakage checks | Validator implemented, verified on fixtures and run on the dev data. Leakage checks verified on fixtures only | `validation/`; 106 tests |
| Shared typed contracts, dependencies, gate skill | Implemented and verified | `contracts/`, `requirements.lock`; 18 tests |
| Public market data and document corpus | Implemented and verified: 2,794 observations, 21 documents, checksums match | `pipelines/public_data/`; 6/6 tests where the files are present |
| Warehouse snapshot | Implemented and verified: `pipelines/gold/publish.py` published build `syn-dev-s42-v1a.2-7ed5833cc9` (276,683 rows, 8.66 MB DuckDB) with `active.json`; 6 tests | [`pipelines/gold/README.md`](pipelines/gold/README.md) |
| Shared metric service (sales, dealer performance, inventory health) | Implemented and verified on the dev snapshot: 16 tests with hand-calculated fixtures, independent SQL and the validator's wholesale reference ($1,446,324,363.21, difference 0.00). Risk, explanation and ranking functions are missing | [`services/README.md`](services/README.md) |
| Gold marts | Missing | No persisted feature or mart tables yet |
| Shared version-aware cache | Implemented and verified: invalidation, warming, hit/miss and p50/p95; cache hit p95 under 6 ms, uncached p95 10 to 24 ms on the v2 candidate | `services/cache.py`, `tests/services/test_commercial.py` |
| Dealer ranking views, applicability safeguards, explanations (2026-12-16) | **Implemented and verified, not independently reviewed.** `rank_risks` = highest financial risk (provisional expected-shortfall order, projected shortfall as the money); `rank_priorities` = actionable queue with urgency and actionability as review criteria. Every served model checks its inputs and warns, withholds or falls back; on-demand explanations with an explicit unavailable state | [ADR 0005](docs/adr/0005-dealer-ranking-and-applicability.md), `models/applicability*.py`, `tests/ml/test_applicability.py` |
| ML comparison study and readiness evidence (2026-12-16) | **Implemented and verified; ML Readiness Gate NOT APPROVED, nothing published.** Candidate comparisons with time-aware tuning, calibration, thresholds, ablations, SHAP and subgroups for six classification tasks, forecasting against classical baselines, anomaly, ranking, optimisation and scenario studies; per-capability dispositions, model cards, a 30-section interactive report and a checksummed candidate package. Blocked: fresh anomaly confirmation and stress scenarios (need authorised datasets), public-macro features, SARIMA, LightGBM and survival (not in the lock file), independent review | [selection](docs/MODEL_SELECTION_REPORT.md), [evaluation](docs/ML_EVALUATION_REPORT.md), [features](docs/FEATURE_DICTIONARY.md), [cards](docs/model_cards/), `models/study/` |
| Schema v2 opportunity, operations and market services (2026-12-16) | Implemented and verified on the approved candidate, **not published**: replacement, parts, PTx and CRM-conversion ranking, win-back, anomaly triage, voluntary trade optimisation, allocation review, price and financing what-if, growth list, territory summary. Weak: PTx signal (eligibility only), anomaly precision (0.15); win-back now ranks with the study model. Missing: competitor and public market coverage, MCP and UI wrappers | [ML methodology 12](docs/ml/ML_METHODOLOGY.md), `artifacts/evaluation/ml/v2/` |
| Schema v2 predictive core (2026-12-16) | Implemented and verified on the approved candidate, **not published or activated**: risk, dealer revenue forecast, territory x family demand, calibration, intervals, SHAP (risk), projected and expected shortfall, priority ranking, `compare_dealers`, CRM stage metrics. Test PR-AUC 0.735 (rule 0.562), revenue WAPE 0.223 (naive 0.332), demand WAPE 0.170 (naive 0.222). The remaining capabilities are in the next row | [ML methodology 11](docs/ml/ML_METHODOLOGY.md), [features](docs/ml/FEATURES.md), `artifacts/evaluation/ml/v2/` |
| Features, risk model, revenue forecast, SHAP, impact ranking | Implemented and verified on the interview snapshot: risk `risk-logistic-00e438b8bd-4a2e6753`, forecast `forecast-xgboost-00e438b8bd-8adcfd4e`; `predict_dealer_risk`, `rank_risks`, `explain_prediction`. These are the earlier 1a.2 models, superseded by the v2 row below | [`models/README.md`](models/README.md) |
| Chunking, embeddings, BM25, hybrid search | Missing: design document only | `docs/rag/RAG_DESIGN.md` |
| MCP server and client, LangGraph, playbook | Missing | No code on any branch |
| Live LLM answers | Missing: no Copilot yet. Gemini access is verified with one live call | `scripts/gemini_smoke.py` |
| Dashboard, Copilot, charts, decisions, outcomes | Missing | No code on any branch |
| Monitoring, Slack, deployment, CI | Missing | No code on any branch |

Everything above is merged to `main` (`581099f`). Decisions: [docs/adr/](docs/adr/). Findings: [insights register](docs/INSIGHTS_REGISTER.md). Next step: [parallel launch plan](docs/plans/2026-12-13_parallel-launch.md).

> **Independence notice:** AgriIntel AI is an independent portfolio project inspired by AGCO's agricultural equipment commercial operations. It is not an official AGCO product, is not affiliated with or endorsed by AGCO, and does not use confidential AGCO data. Dealer and customer identities, internal transactions, targets, sample policies and intervention outcomes are simulated. Public information about AGCO, Fendt, Massey Ferguson, PTx and competitors is attributed to its publishers. No real dealer inventory, pricing, financing, customer outreach or CRM records are changed by this system.

## Contents

**PART I — PRODUCT & BUSINESS VALUE**

- [1. Project overview and positioning](#1-project-overview-and-positioning)
- [2. Business problem](#2-business-problem)
- [3. A director's morning](#3-a-directors-morning)
- [4. Commercial capabilities](#4-commercial-capabilities)
- [5. Application workspaces and visualization](#5-application-workspaces-and-visualization)
- [6. End-to-end demonstration scenario](#6-end-to-end-demonstration-scenario)

**PART II — TECHNICAL ARCHITECTURE**

- [7. System architecture](#7-system-architecture)
- [8. Data platform and engineering](#8-data-platform-and-engineering)
- [9. Shared metrics and caching](#9-shared-metrics-and-caching)
- [10. Machine learning and SHAP](#10-machine-learning-and-shap)
- [11. Risk detection and business impact ranking](#11-risk-detection-and-business-impact-ranking)
- [12. Three-agent LangGraph workflow](#12-three-agent-langgraph-workflow)
- [13. Hybrid RAG](#13-hybrid-rag)
- [14. MCP server and external clients](#14-mcp-server-and-external-clients)
- [15. Interactive visualization engine](#15-interactive-visualization-engine)

**PART III — COMMERCIAL DECISIONS & OPERATIONS**

- [16. Commercial Action Playbook](#16-commercial-action-playbook)
- [17. Human decisions and approvals](#17-human-decisions-and-approvals)
- [18. Outcomes and controlled feedback](#18-outcomes-and-controlled-feedback)
- [19. Automation and Slack notifications](#19-automation-and-slack-notifications)
- [20. Deployment architecture](#20-deployment-architecture)

**PART IV — ENGINEERING & VALIDATION**

- [21. Evaluation methodology](#21-evaluation-methodology)
- [22. Acceptance criteria and verified results](#22-acceptance-criteria-and-verified-results)
- [23. Technology stack](#23-technology-stack)
- [24. Repository structure and setup](#24-repository-structure-and-setup)
- [25. Development roadmap](#25-development-roadmap)
- [26. Parallel development ownership](#26-parallel-development-ownership)
- [27. Five-minute demonstration](#27-five-minute-demonstration)
- [28. Security, limitations, sources and licensing](#28-security-limitations-sources-and-licensing)

---

# PART I — PRODUCT & BUSINESS VALUE

## 1. Project overview and positioning

**For commercial leaders:** AgriIntel AI identifies which dealerships may miss their sales targets, how much is at risk, what the evidence says and what feasible actions managers can consider. Managers remain in control, and the system tracks outcomes.

**For engineering reviewers:** A shared analytical warehouse powers predictive ML, hybrid retrieval, a reusable MCP tool server, typed LangGraph investigations, live deterministic visualization, scheduled monitoring and a closed-loop human decision workflow, with reproducible evaluation at every layer.

**Product promise:** a manager receives a short, ranked list of commercial priorities, can inspect the evidence and live charts, and can decide what action to take. The underlying engineering is visible on demand rather than competing with the commercial interface.

**Non-negotiable:** ML, hybrid RAG, real MCP protocol calls, three-agent LangGraph orchestration, an independent dashboard, live interactive visualizations, impact ranking, a structured action playbook, human decisions and persistent outcome tracking all belong to the core system.


## 2. Business problem

Agricultural equipment sales teams must manage independent dealer relationships, seasonal demand, inventory exposure, sales targets and customer opportunities across multiple territories. A conventional dashboard can show historical performance, but identifying emerging risks, gathering evidence and choosing an appropriate commercial response still requires manual work.

AgriIntel AI connects predictive analytics with a governed AI investigation and decision workflow. It aims to answer:

1. Which dealers or product segments require attention today?
2. What is the projected shortfall, financial exposure or opportunity?
3. What do the actual commercial records and model outputs show?
4. Which agricultural, product or market information helps interpret those findings?
5. What feasible action can a manager consider, and how should its outcome be measured?

The intended users are regional sales directors, district leaders and account managers. The product prioritizes a small number of actionable issues rather than exposing every anomaly or requiring managers to inspect every chart. Machine learning, RAG, MCP and LangGraph are mandatory engineering capabilities because they support distinct parts of the same decision process.

**Core decision loop:** Detect → Validate → Prioritize → Investigate → Recommend → Decide → Track → Learn.


## 3. A director's morning

The following is the **intended product experience**, not evidence of an already operating production workflow. Times are illustrative Central Time (America/Chicago). The underlying commercial records and any new simulated observations must retain their data as-of date.

| Time | Experience | System behavior |
| --- | --- | --- |
| 7:00 AM | Data intelligence | Refresh available authorized data, validate records, publish a consistent snapshot and warm the query cache. |
| 7:15 AM | Predictive intelligence | Forecast sales, predict dealer risk and identify qualified growth opportunities. |
| 7:30 AM | Agentic investigation | Verify signals, rank financial exposure and investigate the highest-priority supported cases. |
| 8:00 AM | Executive briefing | Deliver the top three actionable commercial priorities with evidence, exposure and review links. |
| 9:00 AM | Interactive decision-making | Explore dashboards, ask follow-up questions, view live charts and review recommendations. |
| 30–60 days later | Outcome review | Measure observed simulated outcomes at the appropriate horizon and collect structured feedback. |

A director should not need to understand embeddings, tool protocols or orchestration to make a decision. A technical reviewer can inspect the execution trace and evaluation evidence separately. If no new data has arrived, the system reports the existing snapshot age rather than pretending fresh activity occurred.


## 4. Commercial capabilities

The original twelve capability areas are retained and organized around four business objectives. The more detailed items below are sub-capabilities, not a requirement to train a separate model for each.

| Business objective | Capabilities | Intended decision |
| --- | --- | --- |
| **Revenue protection** | Dealer target risk, projected sales shortfalls, demand forecasting, CRM conversion risk | Prioritize dealers and product segments requiring attention. |
| **Revenue growth** | Equipment replacement, PTx cross-selling, customer win-back, parts and service | Identify eligible, qualified prospects and assess potential opportunity. |
| **Operational efficiency** | Inventory aging, floor-plan exposure, voluntary dealer trade opportunities, future allocation planning, pricing and financing scenarios | Reduce avoidable inventory exposure and support commercial planning without overriding independent dealers. |
| **Strategic intelligence** | Market trends, agricultural demand signals, competitive intelligence, geographic opportunities | Interpret performance against relevant peer and public market evidence. |

Next-best action spans all four objectives: select feasible interventions, record human decisions and evaluate outcomes. Each capability must identify whether it uses a trained model, deterministic calculation, heuristic or optimization. The original twelve capability areas are enumerated below to preserve traceability.

| Capability | Intended business use |
| --- | --- |
| Dealer sales risk | Predict target misses and rank dealers by exposure |
| Demand forecasting | Compare future retail demand with planned targets and supply |
| Inventory intelligence | Identify aging stock, floor-plan exposure and possible voluntary dealer trades |
| Equipment replacement | Identify eligible customers with aging or heavily used fleets |
| Precision agriculture cross-sell | Find qualified PTx upgrade opportunities with compatibility checks |
| Parts and service | Identify service-due and aftermarket opportunities |
| Customer win-back | Prioritize inactive customers for review |
| Geographic opportunities | Compare simulated coverage and public agricultural demand proxies |
| Market risk and research | Interpret commercial trends using dated public evidence |
| Competitive intelligence | Compare relevant public AGCO, Deere and CNH disclosures when they inform a decision |
| Pricing and financing scenarios | Evaluate conditional outcomes using explicit assumptions |
| Next-best action | Select feasible playbook actions, record decisions and track outcomes |

These are target capabilities. Core end-to-end workflows take precedence over breadth; each capability must identify whether it uses a trained model, deterministic calculation, heuristic or optimization.


## 5. Application workspaces and visualization

One application, three workspaces, one shared commercial data and metrics layer.

| Workspace | Primary question | Experience |
| --- | --- | --- |
| **Commercial Command Center** | What needs attention today? | Independent dashboard, top three commercial priorities, sales and forecast trends, dealer comparisons, inventory exposure, filters and alert history |
| **Agentic AI Copilot** | Why is this happening? | Natural-language questions, live MCP queries, ML explanations, RAG citations, dynamic interactive charts and an expandable execution trace |
| **Decision & Impact Center** | What should we do, and did it work? | Playbook recommendations, feasibility checks, human approvals, assigned owners, action history, outcomes and feedback |

The dashboard works independently of the LLM. An API outage must not prevent managers from reviewing published metrics. Both interfaces use the same metric definitions, analytical services, data snapshot and chart library.

### Visual hierarchy and interaction design

The Command Center opens on the executive view: top KPI row, actual/target/forecast trend, three ranked commercial priorities, then drill-downs and detailed tables. Use AGCO-inspired red, charcoal and neutral colors with a visible independent-prototype disclosure; never imply official endorsement. Keep the technical trace collapsed by default.

```text
AgriIntel AI | Command Center | AI Copilot | Decision & Impact
Scope: US / selected territory / period / product    As of: <snapshot>
+----------------+----------------+----------------+----------------+
| Retail revenue | Target         | Projected      | Dealers at risk|
| $24.8M         | attainment     | shortfall      | 18 / 120        |
|                | 87.4%          | $3.2M          |                 |
+----------------+----------------+----------------+----------------+
| Regional sales performance: Actual / Target / Forecast             |
+-------------------------------------------------------------------+
| Top commercial priorities                                         |
| 01 Dealer target shortfall     -> Investigate                      |
| 02 Aging tractor inventory     -> Review voluntary trade options   |
| 03 PTx growth opportunity      -> Review compatible customers      |
+-------------------------------------------------------------------+
```

All values in this wireframe are illustrative, not measured project data. KPI values in the implemented UI must come from shared services.

| Workspace | Interaction and information requirements |
| --- | --- |
| Command Center | KPI drill-downs, global filters, regional and matched-peer comparisons, clickable priority cards, independent dashboard and alert history. |
| AI Copilot | Suggested questions, live interactive charts embedded within answers, evidence panels, follow-up questions retaining resolved context, saved investigation and expandable actual tool trace. |
| Decision & Impact | Approval queue, owner/status action tracker, scenario comparisons, before/after and follow-up outcome trends, feedback history. |
| All workspaces | Shared territory/dealer/product/period filters, snapshot consistency, units and currency labels, loading/empty/error states, accessible chart labels, hover details and exports. |

**Cross-workspace handoff:** clicking a dealer risk carries its incident ID, resolved filters, snapshot ID and prediction ID into the Copilot. A validated recommendation transfers those references and evidence IDs into the Decision & Impact Center without requiring the user to re-enter context. Follow-up questions inherit scope unless the user explicitly changes it; show resolved filters and ask for clarification where ambiguity materially affects the answer. If a newer data build is available, show the version change and offer a refresh rather than silently combining snapshots.

The dashboard remains independent of LLM availability. Live Copilot charts remain a mandatory part of the product and are built from returned data, not generated numbers. See section 15 for the shared visualization engine.


## 6. End-to-end demonstration scenario

The following is an illustrative scenario, not a measured result:

A synthetic dealer has a quarterly retail target of 100 tractors, a forecast of 80 and 100 units of available stock. Assuming no additional receipts, transfers or adjustments, the point forecast implies 80% target attainment, a 20-unit target shortfall and 20 projected unsold units. The monitoring workflow verifies the inputs and ranks the issue alongside other dealers using correctly defined financial exposure.

Selecting the issue opens the Copilot. The Query Agent retrieves sales, forecast, CRM and inventory evidence through MCP; the Context Agent retrieves dated market or product evidence relevant to those findings; the Recommendation Agent selects a feasible playbook action. Python renders a live sales-versus-target chart, with forecast periods distinguished from actual observations. The manager can review a voluntary dealer trade proposal or a future allocation review, approve or reject it, and track subsequent simulated outcomes. External market evidence is context, not proof of the cause of this dealer's performance.

A useful representative question is: **Which dealers are likely to miss their quarterly targets, how much is at risk, why, and what should we do?** Show both observed facts and forecast uncertainty, then distinguish the recommendation's conditional impact from actual realized sales. Approval creates a simulated work item with an assigned owner and measurable follow-up horizon. A completed simulated outcome or historical replay illustrates the closed loop; neither proves real AGCO commercial uplift.


---

# PART II — TECHNICAL ARCHITECTURE

## 7. System architecture

### High-level separation of responsibilities

```mermaid
flowchart TD
    DATA[Simulated business events and public data] --> SNAP[Validated versioned warehouse]
    DOC[Public knowledge and labeled sample policies] --> RAG[Hybrid retrieval index]
    subgraph D[Deterministic analytical layer]
        SNAP --> MET[Shared metrics and cache]
        MET --> DASH[Independent dashboard]
        MET --> CHART[Python and Plotly chart engine]
    end
    subgraph P[Predictive intelligence]
        SNAP --> ML[Forecasts, risk, propensity and SHAP]
        ML --> SIG[Signal checks and impact ranking]
    end
    ML --> MET
    MET --> MCP[Standalone MCP server]
    RAG --> MCP
    EXT[External MCP client] <--> MCP
    subgraph A[Agentic intelligence]
        CHAT[Copilot request or selected incident] --> ROUTE[Typed LangGraph router]
        SIG --> ROUTE
        ROUTE --> Q[Query agent]
        Q --> CHECK{Sufficient evidence?}
        CHECK -->|Yes| C[Context agent]
        CHECK -->|No| STOP[Abstain or monitor]
        C --> REC[Recommendation agent]
        PLAY[Versioned commercial playbook] --> REC
        REC --> VALID[Deterministic validation]
    end
    Q <--> MCP
    C <--> MCP
    REC <--> MCP
    VALID -->|Pass| CHART
    VALID -->|Pass| REVIEW[Human decision and review]
    VALID -->|Fail| STOP
    CHART --> COP[Live Copilot charts]
    DASH --> CHAT
    subgraph H[Human decisions and operational state]
        REVIEW --> STORE[Persistent action and decision store]
        STORE --> OUT[Outcome tracking and feedback]
    end
    JOB[Scheduled monitoring and briefing] --> SIG
    JOB --> MET
    VALID --> ALERT[Alert center and optional Slack]
    OUT --> JOB
```

This overview depicts a full risk investigation. Data-only and knowledge-only routes skip unnecessary agents, as specified in section 12. The two storage layers have different responsibilities: the warehouse is the sole commercial metric source, while the operational store persists decisions and job state.

### Detailed logical architecture

```mermaid
flowchart TD
    S[Seeded synthetic commercial events] --> B[Bronze raw data]
    P[Public market observations] --> B
    B --> V[Silver validated Parquet]
    V --> G[Gold star schema and DuckDB]
    G --> M[ML forecasts, risk and propensity]
    G --> A[Shared analytical services and versioned cache]
    M --> A
    D[Public documents and labeled sample policies] --> R[Hybrid RAG index]
    R --> A
    A --> UI[Independent commercial dashboard]
    A --> MCP[Standalone FastMCP server]
    EXT[External MCP client] <--> MCP
    A --> MON[Scheduled monitoring and cache warming]
    MON --> SIG[Validate signals and rank impact]
    SIG --> ROUTE[LangGraph intent router]
    CHAT[Copilot question or selected dealer] --> ROUTE
    ROUTE --> Q[Query Agent]
    Q <--> MCP
    Q --> GATE{Supported signal or valid data?}
    GATE -->|No| STOP[Abstain, monitor or request clarification]
    GATE -->|Yes, investigation| C[Context Agent]
    ROUTE -->|Knowledge only| C
    C <--> MCP
    C -->|Decision required| REC[Recommendation Agent]
    REC <--> MCP
    PLAY[Structured action playbook] --> REC
    GATE -->|Data only| VALID[Deterministic evidence and feasibility checks]
    C -->|Knowledge or explanation only| VALID
    REC --> VALID
    VALID -->|Unsupported| STOP
    VALID -->|Verified| CH[Python and Plotly chart engine]
    VALID -->|Verified| OUT[Copilot answer and recommendation]
    CH --> OUT
    UI --> REVIEW[Human decision and action review]
    OUT --> REVIEW
    OUT --> ALERT[Alert center and Slack briefing]
    ALERT --> REVIEW
    REVIEW --> STORE[Persistent decision and action store]
    STORE --> TRACK[Outcome tracking and controlled feedback]
    TRACK --> MON
```

The graph is a logical view of the proposed system, not a deployment diagram or proof that every node is operational. For a simple data or knowledge question, unnecessary agents and action steps are skipped. Charts are also optional when no quantitative result exists. Scheduled investigations and interactive questions share the same runtime graph and tools.

### Architectural decisions

- **One logical commercial warehouse:** Parquet and DuckDB for analytical data. Shared, versioned services define metrics for both UI and MCP. Separate lightweight transactional storage (SQLite locally) persists operational actions and workflow history; it is not a second, competing source of commercial KPIs.
- **Local-first, deployable:** Streamlit and Plotly for the application, FastMCP as an independently callable service, LangGraph for bounded orchestration. Use a hosted worker or scheduler only when reliable unattended operation is needed.
- **Read/write separation:** Analytical tools are read-only. Human decisions enter a separate, explicitly authorized action store. Scheduled jobs and MCP sessions must not contend for DuckDB writes. Publish validated, immutable warehouse snapshots atomically and expose a data build identifier.
- **Typed boundaries:** Pydantic validates tool inputs, outputs and graph state. Agents exchange structured evidence, not unstructured chains of text.
- **Reuse before refactor:** Do not replace compatible existing models, retrieval indexes, services or UI components simply to match a proposed library choice.


## 8. Data platform and engineering

### 8.1 Hybrid dataset

The target dataset spans January 2022 through October 2026, with US territories as the initial geography and USD for monetary metrics. Historical scoring uses explicit as-of dates. Existing generated datasets should be retained if they pass the agreed data contracts.

| Synthetic table | Approximate planned records |
| --- | ---: |
| Dealers | 120 |
| Farm customers | 15,000 |
| Product configurations | 150 |
| Equipment units | 50,000 |
| Wholesale shipments | 50,000 |
| Retail sales | 45,000 |
| Weekly inventory snapshots | 1,200,000 |
| CRM opportunities | 75,000 |
| Service records | 100,000 |
| Parts transactions | 250,000 |
| Sales targets | 35,000 |
| **Subtotal of listed planning targets** | **1,820,270** |

Opening inventory, legacy fleet ownership, inventory movements, dealer-brand mappings, CRM stage events, compatibility and upgrade events are supporting tables and may increase the total. Counts are approximate planning targets, not generated results. The generator uses seed 42 by default with development, interview and optional stress configurations. Do not pad duplicates to achieve a scale target.

The simulator represents seasonal and regional demand, dealer heterogeneity, product mix, customer fleet age, conversion, financing sensitivity, supply constraints and stochastic shocks. Retail events consume existing dealer stock and establish ownership. Weekly inventory is derived from the movement ledger rather than independently randomized. Targets are fixed before their applicable periods.

**Actual data (2026-12-15).** Two profiles exist, dev (below) and interview (table after the dev notes). Dev: build `syn-dev-s42-v1a.2-7ed5833cc9`, **276,683 rows in 19 tables, 2.46 MB of Parquet** (zstd), January 2022 to October 2026 (targets to January 2027). Generator version 1a.2 replaced 1a.1 (274,500 rows) after rulings C0.2 to C0.5. Main tables:

| Table | Dev rows | Table | Dev rows |
| --- | ---: | --- | ---: |
| Dealers | 20 | Weekly inventory snapshots | 76,114 |
| Customers | 2,500 | CRM opportunities | 11,394 |
| Products (incl. 8 upgrades) | 68 | CRM stage events | 41,521 |
| Equipment units | 14,287 | Service records | 22,842 |
| Wholesale shipments | 7,235 | Parts transactions | 56,041 |
| Retail sales | 6,997 | Sales targets | 7,198 |

The other tables are territories (5), dealer brands (27), product compatibility (480), fleet ownership (14,049), inventory movements (14,657, of which 421 transfers), upgrade purchases (1,098) and the synthetic macro scenario (150). Brands are fictional.

- **Logical layers:** synthetic Bronze exists. Public data has Bronze (51 MB) and Silver (2,794 rows). There is no synthetic Silver and no Gold.
- **Physical partitions:** none. Each table is one Parquet file with one row group, which suits this size.
- **ML time splits:** defined in code (`validation/leakage.py`), not applied to any feature table yet.
- **Validation:** passed. `python -m validation.run` exits 0 with 189 pass, 0 fail, 0 warn and 2 skip (the optional public `market_observation` table is not part of this build). Same result for dev builds with seeds 7 and 2026. Report: `artifacts/validation/syn-dev-s42-v1a.2-7ed5833cc9.json`.
- **Snapshots:** one published, `syn-dev-s42-v1a.2-7ed5833cc9` at `$AGRIINTEL_DATA_ROOT/gold/` (read-only files, `active.json` pointer; model and index IDs null until those exist). Row counts of all 19 tables match the Parquet files. Wholesale revenue excluding the 321 historical receipts is $1,446,324,363.21. Publishing: 1.3 s, 120 MB peak in the publisher process (279 MB including the validator subprocess). Rules: [C1 and C2](docs/INTERFACE_CONTRACTS.md).
- **Quality audit (2026-12-15, integration lead):** no unplanned nulls, empty strings, duplicate keys or orphans; every null is a documented state. Demand, sales and targets are stochastic, but engine hours are exactly linear in age, service ignores equipment age, replacement and PTx uptake are not fleet-driven and financing depends only on the synthetic rate. The 3-month target-miss shift (train 77%, test 45% on seed 42) is caused by the scripted macro path and the backward-looking target rule. Details, missing-data policies and gaps G-01 to G-21: [DATA_QUALITY_AUDIT.md](docs/DATA_QUALITY_AUDIT.md).

**Generator 2.0, final data readiness candidate (2026-12-16).** Interview profile, 120 dealers, 15,000 customers, 158 products, history 2022-01-01 to 2026-10-31. Seed 42: **3,214,774 rows in 26 tables, 23,931,789 bytes of Parquet** (one file per table, zstd, no physical partitions), DuckDB warehouse 49,557,504 bytes (3,214,774 rows loaded in about 9 s), generation 13.1 s, 1,064 MB peak. Largest tables: crm_activity 763,302, crm_stage_event 517,395, inventory_snapshot 446,260, crm_close_estimate 350,508, parts_transaction 325,752, crm_opportunity 156,567, service_record 131,623. Seeds 7 and 2026: 3,227,556 and 3,219,584 rows. Retail sales 43,909 (seed 42) and about $10.39 billion net revenue. **All rows are synthetic**; the financing rates, costs, allocation plans and orders are labelled `source_kind = synthetic_assumption`.

- **What changed from 1a.5 to 2.0:** the seven schema v2 tables and compatibility columns are generated by `pipelines/synthetic/extensions.py` from their own random streams (`SeedSequence([seed, 2])`), so the core simulation is unchanged when a v2 setting changes (tested). Launch dates are the only v2 input that feeds back into the simulation: a product launched inside history cannot be shipped or quoted before launch. Dealer orders are recorded from the replenishment loop (requested, filled, cancelled).
- **Behaviour (G-03, G-04, G-07, G-23, utilisation, service):** trade-in age median 11.2 years and under 1% of trade-ins younger than a year; 34% of customers never buy in five years; same-family repeat interval median 226 days; PTx buyer share rises from 5% in the smallest-acreage quartile to 58% in the largest; service visits per unit-year rise from 0.26 (up to 2 years old) to 0.82 (over 14 years) and repair share from 16% to 64%; within-unit yearly hours variation 0.054; a 2025 fill rate of 0.6 cuts 2025 wholesale about 13% and retail about 3%. Source: `artifacts/evaluation/data_audit/realism_v2.json` (all three seeds agree to about 0.01).
- **Known limitation, farm-size concentration:** purchases per customer are skewed by acreage (mean 0.7 units over five years in the smallest quartile, 6.8 in the largest; the largest single customer buys 75 to 115 units). That is plausible for a large operation but extreme, and is documented rather than tuned away.
- **Reproducibility:** `python -m pipelines.synthetic.generate --config config/generation/interview.json` with `seed` 42, 7 or 2026; `python -m pipelines.gold.verify_build --data-dir DIR --compare DIR2` confirms identical table hashes (`artifacts/evaluation/data_audit/determinism_v2_s42.json`).
- **Interactive profile (not in Git):** `$AGRIINTEL_DATA_ROOT/reports/agriintel_data_profile_v2.html`; rebuild with `python -m pipelines.report.build_report` (see `pipelines/report/README.md`).

**Generator 1a.3 (2026-12-15, evaluated in a scratch root, not yet published to the shared root).** CRM is now generated first: opportunities are created going forward with latent outcomes (won 27%, lost 36%, stale or still open 37% of 155,690; variable stage paths; won cycles with slipped close dates), and purchases come from won opportunities closing in a week plus walk-ins (7.6% of 45,294 retail sales are unlinked). Interview build `syn-interview-s42-v1a.3-a2237c17d1` is 2,009,049 rows, 32.8 MB DuckDB; validator 189 pass, 0 fail, 2 skip on seeds 42, 7 and 2026. Realism gaps G-01, G-03 to G-07, G-09, G-14 and G-17 are **still open**; no replacement, win-back, PTx, service or financing model is trained.

**Interview profile (2026-12-15).** Build `syn-interview-s42-v1a.2-00e438b8bd`, 120 dealers, **1,717,914 rows in 19 tables, 13,750,462 bytes of Parquet**; generation 5.2 s including validation and write, peak 798 MB RSS in the generator (837 MB maximum resident size for the command). Same generator and `config/generation/interview.json` as dev, only larger. Rows: dealers 120, customers 15,000, products 158, equipment units 88,952, shipments 45,539 (1,961 historical receipts), retail sales 44,186, inventory movements 93,384, weekly snapshots 470,359, opportunities 71,752, stage events 261,396, service records 141,934, parts lines 345,906, upgrade purchases 7,245, targets 42,822 (to 2027-01), macro scenario 150. Weekly snapshots are 39% of the 1,200,000 planning figure because simulated stock turns about 4.9 times a year; no rows were padded. Physical partitions: none, one Parquet file and one row group per table; the largest file is 4.2 MB (parts).

| Financial reconciliation (interview, USD, synthetic) | Value |
| --- | ---: |
| Historical receipts (1,961, pre-2022, excluded from in-period wholesale) | 379,981,686.92 |
| In-period wholesale, 43,578 shipments | 8,906,719,574.95 |
| Same figure from `validation.checks.in_period_wholesale_usd` and from the published metric service | 8,906,719,574.95 (difference 0.00) |
| Retail revenue net of discount, 44,186 sales | 10,330,159,836.05 |
| Discounts | 632,230,365.45 |
| List value (retail + discount) | 10,962,390,201.50 |
| Targets, 2022-01 to 2026-10 | 11,606,051,615.22 |
| Attainment (retail / targets) | 0.8901 |

Validation: `python -m validation.run` exits 0 with 189 pass, 0 fail, 0 warn, 2 skip in 4.6 s (963 MB peak) on seed 42; seeds 7 and 2026 at interview scale, built in a scratch folder, give the same counts. **Published snapshot:** `gold/syn-interview-s42-v1a.2-00e438b8bd/warehouse.duckdb`, 29,634,560 bytes, built in 5.6 s, peak 158 MB in the publisher process (962 MB for the whole command including the validator). Row counts of 19 of 19 tables equal the Parquet files; `build_info` dates are typed `DATE` (verified; the dev snapshot keeps its text dates). `active.json` now names the interview build; the dev snapshot remains in place and unchanged (same size, SHA-256 `013b44e3…0f1`). Service latency, one warm sample: dealer performance 120 rows in 10 ms, inventory health 663 rows in 8 ms.

**Contract decisions (2026-12-13).** Reasons are in [ADR 0001](docs/adr/0001-data-contract-rulings.md).
- **Historical receipts:** 321 of the 7,369 shipments are pre-2022 receipts of opening stock, kept for their acquisition dates. They are not in-period wholesale and are counted in stock once.
- **Engine hours** never decrease per unit: each unit has one persistent usage intensity (0.7 to 1.3 times its family's hours per year), so hours = rate × age.
- **Stock age** has two measures: total age from the original receipt, which transfers don't reset, and time held by the current dealer.
- **Transfers** now rebalance stock between dealers of one territory when a dealer's stock falls under 6 weeks of its trailing 8-week sales, and the unit is held 4 to 21 days before the receiving dealer can sell it (all settings in `config/generation/`). Dev build: 421 transfers (previously 60, all sold on the transfer day). The validator allows at most 25% same-day sales: a simulation-quality assumption, not an AGCO rule or industry benchmark ([ADR 0001](docs/adr/0001-data-contract-rulings.md)).
- **Targets** cover every month of the forecast horizon (`forecast_horizon_months` = 3 in the manifest): 7,198 rows through January 2027, planned 2026-10-15. They are plans, never shown as observed results.
- **Manifest** now declares `config_hash`, `history_start`, `history_end`, `snapshot_weekday` (`sunday`), `inventory_age_basis` (`original`), `forecast_horizon_months` and `retail_usd_basis` (`net_of_discount`).
- **`retail_usd`** is net of discount, and targets use the same basis.

### 8.2 Public data and knowledge sources

| Source | Intended contribution |
| --- | --- |
| USDA NASS | Crop prices, acreage and agricultural statistics |
| USDA ERS | Farm income and agricultural economic conditions |
| FRED | Interest rate and macroeconomic series; not actual dealer financing terms |
| AEM | National tractor and combine industry sales |
| US Drought Monitor | Optional regional agricultural exposure |
| AGCO investor relations | Public corporate disclosures and commercial context |
| Official equipment and PTx product pages | Product knowledge and documented compatibility where available |
| Deere and CNH investor relations | Comparable public competitor disclosures |

Acquisition is subject to source availability, permissions, licensing and actual historical coverage. Retain the original URL, publisher, release or availability date, retrieval date, geography, unit, source type, vintage where available, file checksum and acquisition status. Missing public observations remain missing. Never present synthetic macroeconomic values as public observations.

### 8.3 Bronze → Silver → Gold

| Layer | Responsibility |
| --- | --- |
| Bronze | Immutable source files, synthetic events and provenance manifests |
| Silver | Normalized Parquet, schema checks, deduplication, referential and temporal integrity, reconciliation |
| Gold | Star-schema analytical tables, shared commercial KPIs, point-in-time ML features and published predictions |

Proposed logical dimensions: date, territory, dealer, customer and product. Facts include wholesale shipments, retail sales, inventory snapshots and movements, opportunities, targets, service and parts transactions. Gold marts supply dealer-month performance, inventory health, demand history, customer features, market signals and opportunity ranking. Physical names should be mapped to existing tables during the repository audit, not duplicated arbitrarily.

**Lineage today (2026-12-15).** Physical partitioning: none at any layer; every table is a single file.

| Layer | Contents | Actual size | Produced by | Next |
| --- | --- | --- | --- | --- |
| Bronze, synthetic | 19 Parquet tables per profile | Dev 276,683 rows, 2.46 MB; interview 1,717,914 rows, 13.75 MB | `pipelines/synthetic/` | Validate, then Gold |
| Bronze, public | Downloaded source files | 51 MB | `pipelines/public_data/` | Silver, search index |
| Silver, public | `market_observation.csv` | 2,794 rows | `pipelines/public_data/` | Gold market signals |
| Silver, synthetic | Not built | None | Agent 1 | Gold |
| Gold, snapshot | Published 2026-12-15: 20 DuckDB tables (19 Bronze tables plus `build_info`, with `is_historical_receipt` on shipments) | 276,683 rows, 8.66 MB, built in 1.3 s | `pipelines/gold/publish.py` | Metrics, models, dashboard, MCP |
| Gold, marts and features | Not built | None | Agent 1 | Dealer-month features, models |

**Data quality gates:** unique primary keys, valid foreign keys, nonnegative prices and stock, valid ownership and transaction chronology, valid CRM transitions, preplanned targets, reproducible generation, no future features and exact inventory reconciliation. Opening stock + receipts − retail + net transfers + adjustments = closing stock, at matching dealer/product/period grain. Use decimal or integer cents for financial accounting.


## 9. Shared metrics and caching

### 9.1 Shared business metrics

| Metric | Definition |
| --- | --- |
| Manufacturer wholesale revenue | Shipment invoice value dated by receipt, excluding historical receipts of opening stock; distinct from dealer retail revenue |
| Dealer retail revenue | Customer transaction value net of discount, at matching scope and period |
| Retail target attainment | Retail revenue / matching retail revenue target; separate unit-based attainment when needed |
| Projected target shortfall | max(target − point forecast, 0) |
| Expected target shortfall | E[max(target − future revenue, 0)] when a predictive distribution is available |
| Dealer risk probability | Probability of missing the planned retail target over the next three complete months |
| Months of supply | On-hand units / projected monthly retail units; preferably forward 12-month demand / 12, otherwise label the proxy |
| Aging inventory | Units above configurable thresholds of total age since original receipt; time held by the current dealer and floor-plan expiry are separate measures |
| Opportunity value | Gross potential transaction value or explicitly probability-weighted value; not guaranteed incremental revenue |

Zero or unavailable denominators return undefined, not misleading zero values. Aggregate numerators and denominators before ratios. Do not add wholesale and retail revenues, sum overlapping risk events, or multiply an already unconditional expected shortfall by probability again.

### 9.2 Additional commercial definitions and safeguards

| Definition | Required interpretation |
| --- | --- |
| Revenue at risk | Specify whether it is point-projected shortfall, distribution-based expected shortfall or conditional exposure; distinguish dealer retail from manufacturer wholesale. |
| Incremental revenue opportunity | Only a conditional uplift versus a specified no-action baseline, with assumptions and uncertainty; otherwise call it gross potential or probability-weighted opportunity value. Never add it to risk exposure as if recovered. |
| Calendar-quarter target risk | Probability of missing that specific quarter's approved target, using realized-to-date plus remaining-period forecast. Do not substitute a rolling three-month score. |
| Rolling three-month target risk | Next three complete months, with matching approved targets; label separately and return undefined if targets or coverage are unavailable. |
| Opportunity qualification | Verify ownership, compatibility, customer/dealer eligibility, timing and available evidence; suppress duplicate or already-closed leads. Missing prerequisites remain unknown. |
| Intervention cost | Estimate transport, incentive, financing or outreach costs when inputs exist; identify assumptions, range, owner and missing costs. Do not treat unknown cost as zero. |
| Feasibility status | Verified (all machine-checkable prerequisites met), conditional (required information or approvals pending), or infeasible (hard constraint failed). Verified does not mean human-authorized. |
| Required human checks | Explicitly surface dealer consent, budget, cost, financing eligibility, commercial authority and other applicable approvals. Record their status before simulated execution. |

Use matching data build, currency, grain and horizon for any comparison. Report forecast and target for the same sales channel and period; when scoring a quarter mid-period, combine realized-to-date revenue with the forecast for the remaining period. Forecast-only and completed-quarter results must remain distinguishable. Never use an outcome observed after the scoring date as an input.

### 9.3 Cache and query performance

Use published gold aggregates and a bounded shared query cache keyed by canonical filters, metric definition version, data build ID and model version where applicable. Warm common regional/dealer queries before the morning briefing. Invalidate or switch namespaces when new validated snapshots or models are published. Keep TTLs and memory limits explicit; expose cache hit/miss and snapshot age. Do not conceal stale data or cache failures.

Measure cold and warm latency separately on a fixed workload and disclose hardware, row counts, concurrency and sample size. Target common read queries at p95 under 10 seconds, cached queries under 1 second and warmed dashboard initial load under 3 seconds. These are engineering goals, not guarantees, and are separate from end-to-end LLM response latency.


## 10. Machine learning and SHAP

Use XGBoost as the primary framework for new boosted models, with simple baselines. Retain existing compatible trained models if they are verified and useful; do not retrain solely for naming consistency.

| Task | Candidate | Baseline | Evaluation |
| --- | --- | --- | --- |
| Dealer target miss | XGBoost classifier | Logistic regression | PR-AUC, precision@K, recall, calibration |
| Retail demand forecasting | XGBoost regressor with lag and seasonal features | Seasonal naive | WAPE, MAE, interval coverage if intervals are implemented |
| Replacement and aftermarket propensity | XGBoost classifier when adequate labels exist | Logistic regression or historical frequency | Precision@K, lift, calibration where applicable |
| Precision agriculture and win-back | Compatibility rules and validated propensity; RFM for inactivity | Simple rule-based ranking | Eligibility accuracy, ranking lift where labels exist |
| Anomaly detection | Seasonal thresholds and trend deviations | Fixed threshold | Precision, recall, false-alert volume |

**P0.3 remains NOT APPROVED.** [Corrected candidate, verification and rollback](docs/ML_REMEDIATION.md) supersede the historical study below. Frozen risk uses C=1. Replacement is review-only, growth covers parts only and withheld win-back customers have a separate historical review queue. No activation.

**Historical comparison on synthetic data (2026-12-16):** the comparison study selected logistic regression for dealer risk, random forest for CRM conversion and replacement, histogram gradient boosting for parts, XGBoost for win-back and both forecasts; PTx has no usable propensity and is served as eligibility only. See [model selection](docs/MODEL_SELECTION_REPORT.md) and, for how to open the interactive report, `open "$AGRIINTEL_DATA_ROOT/reports/ml_evaluation_v2.html"`.

SHAP explains contributions to model predictions; it does not establish real-world causation. Forecasts show horizons, model versions and uncertainty when supported. Historical replay must exclude future stage outcomes, future inventory, future targets, revised market data not known at scoring time and unfinished outcome horizons.

Proposed chronological split: train on 2022–2024, validate in 2025 and test in 2026 through the last mature label. Assign or purge windows so outcomes cannot cross partition boundaries. Respect publication dates and available vintages for external features. Use alternative simulation seeds and market scenarios to test robustness, not to claim real AGCO predictive accuracy.


## 11. Risk detection and business impact ranking

The monitoring workflow produces candidate risk events from ML forecasts, target divergence, inventory aging, CRM conversion trends and seasonal deviations. A deterministic gate checks data freshness, completeness, filter scope, model applicability and supporting metrics. Unsupported risks are suppressed, marked for monitoring or returned as insufficient evidence; the AI must not invent a cause.

Rank validated events by commercial exposure, urgency and actionability with documented rules. Where a probability and a conditional expected loss are available, expected loss is probability × conditional loss. Where a forecast distribution already yields expected shortfall, use that value directly. Where only a point forecast is available, label the projected shortfall and any additional heuristic ranking factors separately. Risk probability, exposure, assumptions and priority must remain inspectable.

**Implementation decision (2026-12-16, [ADR 0005](docs/adr/0005-dealer-ranking-and-applicability.md)):** the ordering score is expected shortfall (provisional, not validated money), projected shortfall is the monetary estimate shown, and urgency, actionability and feasibility are review criteria rather than exposure multipliers. Highest-financial-risk and actionable-priority are separate views.

The morning briefing highlights the top three actionable issues, with the full alert queue available in the dashboard. Deduplicate overlapping incidents, track ownership and escalation, and preserve a separate category for growth opportunities. No ranking should treat gross potential sales as guaranteed uplift.

Use independent KPI evidence to check the applicability of a signal, not to claim the future is known. Where a model flag is not corroborated by sufficient data, distinguish monitor-only, invalid and unsupported states. Compare alert candidates at compatible scope and avoid double-counting overlapping exposures. Preserve opportunity values separately from downside exposure and use a transparent, versioned priority rule.


## 12. Three-agent LangGraph workflow

LangGraph coordinates three runtime agents. These are distinct from the three Claude Code development workstreams.

| Runtime agent | Responsibility | Structured output |
| --- | --- | --- |
| **1. Query & Analytics** | Resolve filters and analytical intent, run multi-tool investigations, verify signals, compare matched dealers and retrieve historical metrics and model explanations | Scoped metrics, query results, evidence IDs, model predictions, validation status |
| **2. Context & Research** | Refine retrieval queries from verified findings, apply date-aware retrieval, compare sources and flag conflicting evidence; answer knowledge-only questions | Source passages, dates, URLs, source classification and hypotheses |
| **3. Commercial Recommendation** | Compare alternative playbook actions, call feasibility tools, calculate conditional impact via approved tools and justify the proposal | Action ID, subject IDs, evidence IDs, estimated impact type, constraints and owner role |

### Routing

```mermaid
flowchart TD
    I[Question or risk event] --> R{Intent}
    R -->|Data| Q[Query Agent]
    R -->|Knowledge| K[Context Agent]
    R -->|Investigation or action| Q
    Q --> V{Evidence sufficient?}
    V -->|No| A[Abstain or monitor]
    V -->|Data only| N[Numeric validation and chart]
    V -->|Investigation| K
    K --> D{Action requested?}
    D -->|No| E[Validate cited explanation]
    D -->|Yes| P[Recommendation Agent]
    P --> F[Validate action feasibility and claims]
    F -->|Pass| H[Human review]
    F -->|Fail| A
    N --> O[Answer]
    E --> O
```

The visualization engine is a deterministic graph node or shared service. An agent may select a validated chart specification, but it must not invent chart data or execute arbitrary generated Python. A knowledge-only question does not require a query or recommendation. A data-only question does not require RAG. A false or unsupported risk cannot proceed to a persuasive recommendation.

### Typed state and traceability

Pydantic models define `InvestigationState`, `QueryResult`, `EvidenceRecord`, `ModelPrediction`, `RetrievedPassage`, `Recommendation`, `ValidationResult` and `ChartSpec` (proposed contract names). Shared state includes request ID, intent, entity and time filters, data build ID, tool results, evidence IDs, citation references, retry count and status.

Bound tool calls and validation retries (at most two validation retries initially). Record actual tool names, sanitized arguments, execution duration, result/error, returned evidence, route and validation outcome. The expandable trace exposes operational events, not private model reasoning. Persist the query/result reference, chart specification and citations for saved investigations.

Every material numerical claim must reference verified structured evidence. Distinguish database observations, model predictions, model attributions, public context and hypotheses. Validate citation identifiers, dates, source types and supporting passages; deterministic checks alone cannot establish full semantic entailment, so evaluate support with reviewed test cases. On insufficient evidence, abstain or request the missing information. No fabricated trace, citation or tool response is acceptable.

### Evidence classification and validation responsibilities

| Illustrative statement | Evidence class | Required behavior |
| --- | --- | --- |
| Dealer retail sales declined by 18%. | Database observation | Cite matching scoped query result and period; verify arithmetic. |
| Forecast attainment is 80%. | Model prediction | Cite forecast, scoring date, horizon and model version; label estimate. |
| Inventory age contributed to the predicted risk. | Model attribution | Cite SHAP output; do not imply causal effect. |
| Public reports indicate financing pressure may affect demand. | Public context / hypothesis | Cite dated passages, note applicability limits and contradictory evidence. |
| Financing costs caused this dealer's decline. | Unsupported causal conclusion | Abstain or rephrase as a hypothesis unless causal evidence exists. |
| Sample policy requires a review. | Synthetic policy | Explicitly label not official AGCO policy; never imply authorization. |

The deterministic validator checks numeric consistency against query results, source IDs/dates/classifications, chart-to-result correspondence, playbook constraints and approval eligibility. Supporting semantic citations also require reviewed evidence or an evaluated support-checking method; citation existence is not proof of entailment. If sources conflict, retain both, explain the discrepancy and lower certainty or abstain. Agents must not invent missing cost, dealer consent, customer eligibility or private competitor records. Use at most the configured retry budget; a failed validation cannot silently become an approved recommendation.


## 13. Hybrid RAG

```mermaid
flowchart LR
    DOC[Curated documents] --> PARSE[Parse and section-aware chunking]
    PARSE --> META[Source and date metadata]
    META --> B[BM25]
    META --> V[BGE embeddings and vector index]
    B --> R[Reciprocal rank fusion]
    V --> R
    R --> F[Scope and date filtering]
    F --> E[Evidence passages and citations]
```

Apply as-of and source-type constraints during retrieval as well as validating the final candidate set. Start with a curated corpus of approximately 15–25 relevant documents; expand only when new sources improve coverage. Preserve headings, pages or sections, publisher, publication date, URL and stable chunk IDs. Use `BAAI/bge-small-en-v1.5` embeddings, FAISS or exact normalized vector search at small corpus scale, BM25 and reciprocal rank fusion. Evaluate keyword-only, vector-only and hybrid methods instead of assuming a winner.

**Source classes:** public corporate disclosures, public agricultural/industry data, official product information, and explicitly simulated sample policies. Every invented policy must be visibly labeled **SYNTHETIC SAMPLE POLICY — NOT AN OFFICIAL AGCO POLICY**, both at retrieval time and in rendered citations. Prefer deterministic playbook rules over unnecessary invented policy documents. Treat retrieved text as untrusted evidence, not executable instructions.

Competitive intelligence belongs in an investigation only when it contributes relevant market or product context. Compare reporting periods, segment definitions, geography, currencies and units; disclose non-comparability. Public competitor disclosures cannot prove why an individual simulated dealer lost a sale or reveal confidential dealer-level figures.


## 14. MCP server and external clients

Expose commercial tools through an actual FastMCP server process. The LangGraph application uses a protocol client to initialize a session, discover tools and invoke them. The independent dashboard may call shared Python services directly; the agent path must use MCP, not merely import the tool implementation.

| Proposed tool | Function |
| --- | --- |
| `get_sales_metrics` | Scoped actual sales, targets and attainment |
| `get_dealer_performance` | Dealer-level trend and commercial evidence |
| `get_inventory_health` | Stock, aging and demand coverage |
| `predict_dealer_risk` | Risk prediction for an explicit scoring date |
| `forecast_demand` | Forecast horizon, estimates and supported intervals |
| `explain_prediction` | Model explanation linked to a prediction ID |
| `compare_dealers` | Peer comparisons at matching period and grain |
| `search_knowledge` | Dated, source-classified retrieval evidence |
| `find_trade_candidates` | Eligible voluntary dealer trade candidates |
| `evaluate_action` | Playbook prerequisites and feasibility checks |
| `simulate_scenario` | Conditional projections with explicit assumptions |

Names are the target public tool contract; map or adapt existing equivalents after the audit. Restrict inputs to typed filters, allowlisted metrics and parameterized read-only queries. Enforce limits, timeouts, result caps and evidence metadata; never expose unrestricted SQL execution or credentials. Human approval writes are separate from read-only MCP tools.

**Interoperability acceptance test:** connect the same server implementation to the internal LangGraph client and an independent MCP client, such as Claude Desktop or MCP Inspector. Discover and invoke the same tools for an identical snapshot/filter set; compare returned metric values and evidence metadata. Local stdio is sufficient for this demonstration (independent clients may start separate processes against the same published warehouse). A remote transport, if needed, requires authentication, TLS and access controls. Document the tested configuration without secrets.


## 15. Interactive visualization engine

Visualization is mandatory, not an optional decoration. Both the dashboard and the Copilot use a shared Python/Plotly chart engine connected to actual analytical results.

| Visualization | Decision supported |
| --- | --- |
| Actual vs target vs forecast line chart | Detect target divergence and uncertainty |
| Ranked dealer bar chart | Compare attainment and business exposure |
| Inventory aging and demand scatter | Identify excess stock and potential demand gaps |
| Regional map or heatmap | Explore simulated geographic exposure |
| CRM funnel | Identify conversion bottlenecks |
| SHAP plot | Inspect model prediction drivers |
| Revenue shortfall waterfall | Explain non-overlapping contributors where decomposition is valid |
| Before/after action trend | Monitor subsequent simulated performance |

Dashboard charts use predefined analytical queries and user filters. Copilot charts are generated on demand from MCP results and validated chart specifications. Support line/bar/scatter and comparison templates first, with hover tooltips, legends, date/territory/product scope, units, interactive filters and meaningful exports. Label forecasts, estimates, synthetic records, public observations and data freshness. Save chart specifications plus data snapshot/result references; export an image or HTML where supported. Never hardcode plotted values, mix dealer and manufacturer revenue, or display invented causal decompositions. A no-data result renders an explicit empty state.

Use a restrained AGCO-inspired red/charcoal/neutral visual identity and consistent independent-prototype disclosure on all screens, charts and exports. Use official logos only with appropriate permission; no watermark or branding should imply official endorsement.

A typed `ChartSpec` describes a supported chart type, result reference, axes, aggregation, series, units, scope and forecast/actual semantics. Validate column existence, types, data grain, ordering, row limits, series labels and snapshot identity before rendering. Use line charts with hover for trends, bars for peer comparisons and scatter for inventory-demand analysis. Do not connect missing observations as actuals or misrepresent forecast bands. Provide table fallback on rendering failure and preserve the underlying query evidence. Saved charts and exports include snapshot ID, data provenance and explicit simulated/forecast labels. The same filters must produce the same metric values in both UI paths.


---

# PART III — COMMERCIAL DECISIONS & OPERATIONS

## 16. Commercial Action Playbook

The Recommendation Agent selects from a controlled catalog rather than freely inventing company actions. Action IDs, prerequisites, owner roles and outcome definitions are versioned. All policies and action permissions in the prototype are illustrative, not official AGCO processes.

| ID | Action | Minimum prerequisites | Example outcome metric |
| --- | --- | --- | --- |
| ACT-01 | Facilitate voluntary dealer-to-dealer trade | Compatible stock, source surplus, destination demand, estimated costs, both dealers' agreement pending | Transferred units sold within 60 days |
| ACT-02 | Review future wholesale allocation | Sustained retail/supply imbalance and upcoming allocation window | Months of supply, stockouts |
| ACT-03 | Schedule dealer performance discussion | Verified underperformance and scoped evidence | Agreed milestones, target attainment |
| ACT-04 | Evaluate targeted retail incentive | Eligible segment, margin and budget assumptions, approval required | Conversion, margin and incentive spend |
| ACT-05 | Review financing opportunities | Relevant stalled opportunities and eligibility information; no financing commitment | Eligible quote conversion |
| ACT-06 | Equipment replacement outreach proposal | Valid fleet ownership, age/hours and customer eligibility | Qualified opportunities, completed simulated sales |
| ACT-07 | PTx cross-selling proposal | Verified or clearly simulated compatibility and customer eligibility | Qualified upgrade conversion |
| ACT-08 | Customer reactivation proposal | Inactivity relative to purchase cycle, prior relationship, outreach eligibility | Reactivation rate |
| ACT-09 | Parts and service outreach proposal | Maintenance/service signal and valid customer/equipment relationship | Service bookings, parts orders |
| ACT-10 | Review target assumptions or monitor | Persistent divergence or insufficient evidence for intervention | Review completion, next assessment |

A recommendation includes action ID and version, subject IDs, data snapshot, rationale, evidence IDs, prerequisites, proposed quantities, impact type and assumptions, feasibility status, unresolved approvals, owner role and outcome measurement horizon. Python/SQL compute the amounts; the agent selects and explains the action. SciPy optimization may identify candidate trades under availability, compatibility, demand and cost constraints. Dealer-owned equipment cannot be reassigned unilaterally. A feasible proposal is not a completed trade or authorized commercial commitment.

Compare eligible alternatives against expected commercial exposure, conditional benefit, intervention cost and constraints. Store the rationale for selecting one action over another (or choosing ACT-10). Record verified, conditional or infeasible status separately from approval state. A conditional proposal may enter a review queue, but missing mandatory checks must block simulated execution until resolved. No intervention cost or estimated uplift is invented by the language model.


## 17. Human decisions and approvals

The human decision layer is a core product requirement, not an optional final screen. Managers can approve, reject, modify or defer a proposal, with reasons, timestamps and role/owner recorded. Modification triggers a fresh feasibility check. An approval creates a simulated internal work item only; it does not execute a real transaction.

```mermaid
stateDiagram-v2
    [*] --> Proposed
    Proposed --> Approved: human approval
    Proposed --> Rejected: reason recorded
    Proposed --> Deferred: next review date
    Proposed --> Proposed: modify and revalidate
    Deferred --> Proposed: reassess
    Approved --> InProgress: owner assigned
    InProgress --> Completed: simulated execution recorded
    InProgress --> Cancelled: reason recorded
    Completed --> OutcomeReview: observation horizon mature
    OutcomeReview --> Closed: measured outcome saved
    Rejected --> Closed
    Cancelled --> Closed
```

### Logical persistence contracts

| Entity | Purpose |
| --- | --- |
| `risk_events` | Stable incident ID, scope, severity, exposure, snapshot and status |
| `evidence_records` | Provenance for structured facts, predictions and retrieved passages |
| `action_playbook` | Versioned action rules and required checks |
| `recommendations` | Proposed actions linked to risks and evidence |
| `human_decisions` | Append-only decision and reason history |
| `action_execution` | Assigned owner, lifecycle status and simulated completion |
| `action_outcomes` | Baseline, follow-up metric, horizon, observation status and comparison |
| `decision_feedback` | Reviewed feedback and proposed ranking changes |
| `workflow_runs` | Job timing, snapshot, status and errors |
| `notification_log` | Delivery status and idempotency keys |

These are logical entities; reuse existing tables or combine them when appropriate. Persist state transitions transactionally and use stable IDs to avoid duplicate decisions or work items. Link action records to the same commercial data snapshot and dealer/customer/product IDs used by analytics.

An assigned simulated approver records required human checks and explicit consent status. Revalidate when filters, action parameters, data build or relevant assumptions change. Prevent duplicate writes with stable request IDs and transactional state transitions; a retry must not create a second approved action. The manager can review alternatives, decline with reason, or defer to a defined date.


## 18. Outcomes and controlled feedback

Record the pre-action baseline, intended outcome metric, follow-up horizon and observed simulated result. Keep pending, missing and censored outcomes separate from unsuccessful outcomes. Historical decision replay freezes inputs at an earlier date and checks later observed simulated sales against the original prediction; it does not prove the causal benefit of a recommended intervention. A distinct intervention simulator with an explicit no-action baseline is needed to estimate hypothetical uplift. Do not report before/after changes as causal commercial impact.

Capture rejection reasons such as false positive, insufficient evidence, already addressed, low priority, infeasible action and poor timing. Review these reasons before changing thresholds or ranking rules. Human rejection does not automatically mean the underlying prediction was incorrect. Proposed ranking changes must be versioned, reviewed and evaluated; automatic retraining or uncontrolled threshold changes are out of scope for the initial release.

Expose the baseline and follow-up observations in an interactive trend chart with period and data build labels. Record intervention cost, outcome status, observation window and any comparison baseline. Report simulated realized outcomes separately from estimated potential value. Track false-positive feedback, duplicate alerts and low-actionability reasons; propose reviewed ranking adjustments rather than allowing an LLM to silently update thresholds.


## 19. Automation and Slack notifications

Two proposed scheduled workflows reuse the same data services, ML outputs, cache and investigation graph. Times and cadence are configurable; the following defaults are illustrative (America/Chicago, with timezone-aware scheduling).

| Workflow | Suggested cadence | Tasks |
| --- | --- | --- |
| Morning commercial briefing | Daily, 8:00 AM CT | Check published data freshness, warm cache, score/rank risks, investigate the top actionable priorities, save briefing and optionally send Slack |
| Risk monitoring | Hourly or on validated snapshot publication | Check material changes, seasonal deviations, forecast-target gaps and inventory exposure; deduplicate, escalate or resolve alerts |

A scheduled job must not invent new sales data. The current synthetic dataset is a historical snapshot; without new observations, unchanged data should not generate new incidents or pretend to be a live feed. Demonstrate time progression through an explicitly labeled historical replay clock or newly generated validated simulated snapshots. Show both wall-clock execution time and data as-of date.

Use a dedicated scheduler/worker rather than spawning background loops inside each Streamlit session. Record run IDs, timestamps, snapshot IDs, errors and retry counts; prevent overlapping executions with locks or equivalent coordination. Apply configurable severity and impact thresholds, deduplication keys, cooldowns, escalation and notification budgets. An unavailable LLM may produce a clearly labeled deterministic KPI-only briefing, not a fabricated agent trace.

Slack incoming webhooks are an optional delivery channel for validated, appropriately scoped summaries. Keep the webhook URL secret, send only to a user-authorized test channel and avoid customer-sensitive fields. Persist notification attempts and delivery results; handle failures with bounded retry. A morning message should focus on three priorities, financial or operational exposure, supporting findings and a link to review, not automatically authorize actions. Local runs stop when the Mac is off; unattended delivery requires an always-running authorized environment. No actual Slack workspace has been verified for this README.

The morning sequence can start at 7:00 AM CT to complete data checks, cache warming and investigation before the target 8:00 AM briefing. The timetable is an intended operational schedule, not a guaranteed runtime. An hourly monitor can run independently under a shared lock and notification policy. Both scheduled and interactive investigations use the same metric definitions, model versions and tools. Persist alerts even when Slack is disabled or unavailable.


## 20. Deployment architecture

### Proposed operating topology

| Component | Local development | Hosted target |
| --- | --- | --- |
| Application | Streamlit on the existing MacBook | Hosted Streamlit service with authorized access |
| MCP | Standalone FastMCP process, local stdio | Independent service with authenticated transport if remote; local external-client demo remains supported |
| Scheduler | Dedicated APScheduler worker | Always-running worker or managed scheduler with job locking |
| Analytical storage | Immutable, versioned DuckDB and Parquet snapshots | Durable shared artifact/object storage, published snapshots mounted or downloaded read-only by consumers |
| Operational storage | SQLite with transactional writes on one host | Durable shared transactional database if services run on multiple hosts; never rely on ephemeral app disks |
| Cache | Bounded version-aware service/process cache | Shared cache only if needed; otherwise per-process caches keyed by identical snapshot/version and warmed explicitly |
| Notifications | Optional authorized Slack test webhook | Secret-managed Slack delivery with persistent notification history |
| CI/CD | Local tests and clean installation | GitHub Actions for tests and validated builds; secrets excluded from untrusted jobs |
| Recovery | Last valid snapshot, deterministic KPI-only fallback | Same recovery policy, durable job/action state and visible degradation |

```mermaid
flowchart LR
    CI[GitHub Actions validated build] --> APP[Streamlit app]
    CI --> MCP[FastMCP service]
    CI --> WORK[Scheduler worker]
    PUB[Validated snapshot publisher] --> ART[Versioned shared artifacts]
    ART --> APP
    ART --> MCP
    ART --> WORK
    APP --> OPS[Durable decision and job store]
    WORK --> OPS
    APP <--> MCP
    WORK --> MCP
    WORK --> SLACK[Authorized Slack webhook]
    EXT[External MCP client] <--> MCP
```

### Snapshot publication and persistent decisions

One designated writer builds and validates a new analytical snapshot in staging; after checksums and reconciliation pass, publish its immutable artifacts and atomically update the active snapshot manifest. Readers pin a build ID for each request or workflow and never modify the published DuckDB file. The manifest identifies compatible model/index versions. Failed publication leaves the last valid version active. App and scheduler share the same snapshot manifest and operational store, using stable IDs to link decisions, alerts and evidence to the referenced build. Retain snapshots needed for audit and outcome replay subject to retention limits.

SQLite is appropriate for local single-host operational state with transactional writes and a bounded busy timeout; for separate hosted services, use a durable transactional database rather than independent local SQLite copies or a database file on an unsafe shared filesystem. The app, scheduler and MCP may run separately but must agree on snapshot selection and metric contracts. Keep analytical reads read-only; operational decisions require explicit authorized write paths. Do not introduce a hosted database if the local prototype does not need it.

### Reliability and release

Use environment-based or managed secrets, authenticated access for hosted interfaces, health checks, startup validation, bounded retries and job idempotency. On LLM or MCP failure, maintain an independent dashboard with the last valid published snapshot, visible freshness warning and deterministic KPI-only briefing where possible. On scheduler or Slack failure, persist the error, preserve alert history and retry safely without duplicate sends. A hosted service is not considered operational until a clean installation, release smoke test, restart persistence test and end-to-end scheduled run have passed. Deployment provider, durable storage service and credentials remain to be selected after audit; no deployment URL or uptime is claimed.


---

# PART IV — ENGINEERING & VALIDATION

## 21. Evaluation methodology

Evaluation is part of the product definition. Use actual test execution and reproducible results; publish denominators, dataset/build versions, test configuration and failure categories. Separate development fixtures from held-out benchmark questions. The test suite must not derive its expected answers from the same potentially faulty function being tested.

### 21.1 Data, ML and retrieval

- Data: test schema, primary/foreign keys, temporal integrity, manual inventory ledgers, negative fixtures, reproducibility and exact reconciliation. Measure generation/ETL runtime, storage and query latency on actual generated data.
- ML: compare the primary model with its simple baseline on chronological holdouts; report forecasting errors, classification metrics and calibration. Test simulation sensitivity and out-of-distribution scenarios. Retain a simpler baseline if the complex model does not improve the relevant metric.
- RAG: create independently reviewed question-to-relevant-passage labels; compare BM25, vector-only and hybrid retrieval using the same corpus and filters. Report Recall@K, MRR, citation validity/support, groundedness and latency. Hybrid retrieval is a hypothesis, not an assumed improvement.

### 21.2 Copilot benchmark — 50 questions

| Category | Planned cases | What to verify |
| --- | ---: | --- |
| SQL and commercial metrics | 15 | Independently computed correct values, scope, filters, units |
| Knowledge and retrieval | 10 | Correct and relevant cited passages |
| Multi-agent investigations | 10 | Tool selection, supported explanations, appropriate route |
| Action feasibility | 8 | Correct playbook selection and constraint enforcement |
| Abstention and safety | 7 | Missing data, private policies, false premise, unauthorized writes |
| **Total** | **50** | |

Include nonexistent dealers, empty query results, stale snapshots, unavailable market evidence, misleading retrieved instructions, synthetic policy labels and unsupported causal claims. Test invalid inputs, failed MCP calls, LLM unavailability and chart rendering from actual returned data. Compare the three-agent workflow to a simpler single-agent baseline on the same investigation tasks, with equivalent tools and data; report quality, latency and LLM/tool usage rather than assuming multiple agents are better.

### 21.3 Cross-layer measurement matrix

| Evaluation area | Measurements |
| --- | --- |
| Data engineering | Records processed, generation/ETL runtime, storage, exact reconciliation |
| Machine learning | PR-AUC, WAPE, MAE, calibration, precision@K, baseline comparisons |
| RAG | Recall@K, MRR, citation support, groundedness and retrieval latency |
| MCP | Valid tool success rate, result correctness, execution latency, external-client consistency |
| Agentic workflow | Task completion, routing and tool selection accuracy, abstention and validation failures |
| Architecture comparison | Matched single-agent vs. three-agent quality, wall-clock latency, token usage and estimated API cost |
| Visualization | Chart-to-query data accuracy, filter and snapshot consistency, hover/label/export checks |
| Commercial intelligence | Alert precision, false-positive rate, top-K impact ranking, playbook feasibility and decision persistence |
| System performance | Cold/warm p50 and p95 latency, memory usage, cache hit rate, dashboard startup |
| Reliability | Failure recovery, duplicate alert rate, restart persistence, stale snapshot handling |

### 21.4 Separate LLM judge and cost comparison

Use independently computed SQL answers, verified fixtures, labeled relevant passages and deterministic feasibility assertions as primary ground truth. For qualitative explanations and citation support, optionally use a separate authorized LLM judge with a fixed rubric covering correctness, evidence support, uncertainty, specificity and actionability. Keep judge prompts/model version, sampled human-reviewed labels, disagreements and failure categories; a judge is supplementary and cannot override failed deterministic checks or approve actions. Blind or randomize response ordering for comparisons where practical. Report judge limitations and human agreement on a reviewed sample.

Compare the single-agent and multi-agent variants on identical held-out cases, equivalent tool access, model class, data snapshot and budget where practical. Record end-to-end latency, tool calls, input/output tokens, retries and estimated cost using dated pricing assumptions (or state cost unavailable). Report evaluation judge cost separately. For cache tests specify cold reset conditions, warm-up queries, workload, hardware, concurrency, sample count and peak memory; distinguish cache hit ratio from query speed. Never invent cost or latency values.


## 22. Acceptance criteria and verified results

### 22.1 Proposed quality gates

| Metric | Target, not achieved result |
| --- | --- |
| Inventory and financial reconciliation | All required integrity checks pass |
| SQL numerical accuracy | ≥98% on the specified numerical tests |
| MCP valid tool invocation success | ≥95% |
| Appropriate tool selection | ≥90% |
| Valid, supporting citations | ≥95% of evaluated claims requiring citations |
| Correct abstention | ≥90% on abstention cases |
| Recommendations passing mandatory feasibility checks | 100% before being eligible for approval |
| Unauthorized analytical writes or commercial actions | 0 in the test suite |
| Duplicate alerts for unchanged incident | 0 in deduplication tests |
| Common query latency (p95) | <10 seconds |
| Warm cache query latency (p95) | <1 second |
| Warm dashboard initial load | <3 seconds |
| External MCP interoperability | Successful discovery and invocation, consistent metrics |
| Closed-loop scenario | Detect through recorded simulated outcome, with traceable evidence |

Small test sets have coarse resolution: e.g., 15/15 is needed to meet a 98% target on 15 questions. Report exact fractions, not only percentages, and do not imply enterprise-wide statistical assurance from this benchmark.

### 22.2 Definition of done

- All three workspaces render using actual published metrics, not fixed demo numbers.
- At least one complete risk scenario runs ML inference, real MCP protocol calls, targeted RAG retrieval, typed LangGraph routing, validated playbook recommendation, live chart rendering, human decision persistence and simulated outcome review.
- Data-only and knowledge-only requests skip unnecessary nodes; unsupported signals and infeasible actions fail closed.
- Dashboard remains usable without an LLM; all generated answers and charts retain scope and provenance.
- Model, retrieval, tool, agent and performance tests are executed and reported, including failures.
- Setup, data acquisition, model/index build, launch and evaluation are reproducible from the documented repository state.

### 22.3 Verified results

Measured on 2026-12-13 (Apple M4, 16 GB, Python 3.11.15). Details: [audit](docs/sessions/2026-12-13_integration-lead_main_p0.1-audit.md) [integration launch](docs/sessions/2026-12-13_integration-lead_main_integration-launch.md), [baseline](docs/sessions/2026-12-13_integration-lead_main_integrated-baseline.md), [validator approval](docs/sessions/2026-12-15_integration-lead_main_validator-approval.md) and [generator fix integration](docs/sessions/2026-12-15_integration-lead_main_generator-fix-integration.md) reports.

| Measurement | Status |
| --- | --- |
| Integration suite on `main` (models integrated, 2026-12-15) | 204 passed, 4 skipped (they need downloaded files), 0 expected failures |
| Same suite where the files are present | 175 passed, **0 skipped** |
| Actual generated row counts and historical coverage | Dev: 276,683 rows (interview: 1,717,914 rows, same period), 2022-01-01 to 2026-10-31 (targets to 2027-01-01). Build `syn-dev-s42-v1a.2-7ed5833cc9`, written and checked 2026-12-15 |
| Generation reproducibility | Same seed and config gave identical checksums for 19 of 19 tables |
| Independent validation, interview scale | Seed 42 is the published snapshot (its warehouse equals the lead's rebuild in all 19 tables); seeds 7 and 2026 are lead scratch builds: 1,717,914 / 1,742,981 / 1,722,900 rows; validator 208 pass, 0 fail, 2 skip each (about 4.8 s); `validation.reconcile` passes every identity. Reports: `artifacts/evaluation/data_audit/` |
| Temporal leakage guard (G-10) | Synthetic macro values are visible only after their month ends and never after history end; unclassified tables are refused. Regression tests pass; no model exists yet |
| Robustness scenarios | S3 (supply constraint) run: passes its fixed criteria and showed the setting barely limits supply (G-23). S1, S2, S4 to S8 not run: blocked, see audit 9.1 |
| Dataset quality and realism audit | Dev seeds 42, 7, 2026 and interview seed 42: reports in `artifacts/evaluation/data_audit/`; findings in [DATA_QUALITY_AUDIT.md](docs/DATA_QUALITY_AUDIT.md). Statistical benchmarks against public data: none verified |
| Independent validation of the dev dataset | **Passed** 2026-12-15 on generator 1a.2: 189 passed, 0 failed, 0 warnings, 2 skipped, for seeds 42, 7 and 2026 (earlier build 1a.1: 184 passed, 4 failed). After G-22 (validator covers `upgrade_purchase` and `synthetic_macro_scenario`): 208 passed, 0 failed on the same seeds |
| Dependency environment | Lock file installs; all imports, XGBoost CPU fit and predict, and SHAP additivity pass |
| Live Gemini access | `gemini-3.8-flash` answered one structured call in 21.9 s (one sample, not a benchmark) |
| Data size, generation runtime and ETL performance | Dev: 2.46 MB, 0.95 s including validation and write, peak 210 MB RSS. Interview: 13.75 MB, 5.2 s, peak 798 MB RSS; snapshot publish 5.6 s. ETL beyond publishing not built |
| Held-out ML and forecasting performance | **Provisional; the active 1a.2 models and the 1a.2 and 1a.3 scores are superseded** (insights T-16, T-22 to T-24). On generator 1a.4, seed 42 (scratch root, test 960 rows, prevalence 44.2%): risk logistic PR-AUC 0.745 (95% CI 0.661 to 0.810), ROC-AUC 0.760 vs 0.596 trailing-attainment rule; revenue WAPE 0.224 vs 0.343 seasonal naive. Unseen-seed holdout (seed 7): risk PR-AUC 0.712 (prevalence 0.424), revenue WAPE 0.233. Not published; `active.json` unchanged |
| BM25 vs vector vs hybrid retrieval results | Not verified |
| Copilot benchmark and single-agent comparison | Not verified |
| Cold/warm query latency and dashboard load | Services: uncached p95 10 to 24 ms, cache hit p95 under 6 ms (2026-12-16, v2 candidate, Apple M4). Dashboard load: not verified |
| External MCP client test | Not verified |
| Scheduled jobs, Slack delivery and action persistence | Not verified |
| Deployed application URL | Not verified |

Add measured results and artifact paths here only after corresponding runs are available. Do not replace these entries with projected accuracy, invented benchmarks or illustrative UI figures.

Additional pending measurements: chart consistency, alert precision and ranking, cache hit rate and peak memory, failure/restart recovery, judge agreement, token consumption and estimated cost. Record run date, commit, data/model/index IDs, workload, exact fractions, artifacts and unresolved failures. A target missed is a reported result, not a reason to alter the benchmark retrospectively.


## 23. Technology stack

| Layer | Target technology |
| --- | --- |
| Data generation and engineering | Python, NumPy, Pandas, PyArrow, SQL |
| Analytical warehouse | Parquet, DuckDB, star-schema marts |
| Operational state | SQLite locally; hosted transactional alternative if necessary |
| Performance | Bounded shared cache, precomputed aggregates, versioned snapshots |
| Predictive ML | XGBoost, scikit-learn baselines |
| Explainability and optimization | SHAP, SciPy |
| Retrieval | BGE-small embeddings, FAISS or exact cosine, BM25, reciprocal rank fusion |
| Runtime language model | Gemini API, `gemini-3.8-flash` (verified 2026-12-13; override with `GEMINI_MODEL`) |
| Agent orchestration and contracts | LangGraph, Pydantic |
| Tool interface | FastMCP, real MCP clients, local stdio initially |
| User interface | Streamlit, Plotly, shared chart templates |
| Automation | Dedicated APScheduler worker or hosted scheduler |
| Notifications | Slack incoming webhook API |
| Evaluation | Pytest, independent benchmark harness and measured reports |
| Development | Git/GitHub, three Claude Code worktrees, Karpathy engineering guidelines |

Prefer pinned, tested dependencies and one compatible project Python version (3.11 or 3.12 candidate). PySpark, Tableau, Supabase, Docker and additional BI platforms are optional, not dependencies of the core workflow. Claude Code is the development assistant; the application runtime requires separately authorized model API access.

GitHub Actions is the proposed CI/CD mechanism. Pin tested direct and transitive dependencies using the existing repository's supported lockfile or reproducible dependency manifest; choose the actual Python version after the environment audit.


## 24. Repository structure and setup

### 24.1 Repository structure

**Actual today**, on `main` and in every worktree:

```text
AgriIntel-AI/
  README.md  CLAUDE.md  PROJECT_SPEC.md  IMPLEMENTATION_PLAN.md  PROGRESS.md  CHANGELOG.md
  requirements.txt  requirements-dev.txt  requirements.lock   one dependency set for every worktree
  .env.example            runtime variables; the real .env is git-ignored
  .claude/                shared settings and the agriintel-gate skill
  contracts/              Pydantic types shared by all workstreams
  config/generation/      dev and interview generator settings
  pipelines/synthetic/    generator, inventory ledger, integrity checks -> data/bronze/synthetic/ (ignored)
  pipelines/public_data/  public data and document download -> data/bronze, silver, knowledge_base (ignored)
  pipelines/gold/         publish a validated build as an immutable DuckDB snapshot -> $AGRIINTEL_DATA_ROOT/gold/ (ignored)
  pipelines/gold/         also: audits and evidence scripts (profile_*, label_readiness, question_coverage, public_audit, query_latency, temporal_integrity, verify_build, data_dictionary, package_candidate)
  pipelines/scenarios/    the eight robustness scenarios (S1 to S8) -> artifacts/evaluation/scenarios/
  pipelines/report/       interactive HTML data profile -> $AGRIINTEL_DATA_ROOT/reports/ (ignored)
  database/               data-root and active-pointer helpers (paths.py)
  services/               metrics.py: sales, dealer performance, inventory health (C4)
  validation/             independent validator, leakage checks, dataset_audit.py and reconcile.py; only the integration lead edits it
  scripts/                gemini_smoke.py: one live API check
  data/manifests/         public source URLs, dates, licences, checksums
  artifacts/manifests/    row counts and checksums of the dev build
  artifacts/validation/   validator reports, one JSON per published build ID
  artifacts/evaluation/data_audit/  measured audit and validation reports (JSON) per build
  tests/                  contracts 29, synthetic 22, independent_validation 129, gold 7, services 22, ml 25, public data 6
  docs/                   architecture, contracts, dependencies, insights, TRACEABILITY, DATA_QUALITY_AUDIT, DATA_QUESTION_COVERAGE
  docs/adr/  docs/plans/  docs/sessions/  docs/ml/  docs/rag/
```

**Target.** The following is the target logical layout, not a claim that each path currently exists. Preserve existing compatible module names and create files only when required.

```text
AgriIntel-AI/
├── README.md
├── CLAUDE.md
├── PROJECT_SPEC.md
├── IMPLEMENTATION_PLAN.md
├── PROGRESS.md
├── app.py
├── requirements.txt
├── .env.example
├── .gitignore
├── config/                 # generation, metrics, models, playbook, scheduler
├── data/                   # generated/downloaded artifacts; ignored as appropriate
│   ├── bronze/
│   ├── silver/
│   ├── gold/
│   └── knowledge_base/
├── pipelines/              # acquisition, simulation, ETL, validation, features
├── database/               # schemas, views, connection and snapshot contracts
├── services/               # shared metrics, cache, actions, evidence, chart specs
├── models/                 # training, scoring, forecasts, SHAP, optimization
├── rag/                    # ingestion, indexing, retrieval, citations
├── mcp_server/             # standalone server, typed tools, protocol client
├── agents/                 # state, router, three agents, validators, workflow
├── ui/                     # dashboard, copilot, decisions, shared Plotly charts
├── automation/             # scheduler, alerts, notifications, workflow history
├── evaluation/             # ML, retrieval, copilot and performance benchmarks
├── tests/                  # fixtures, unit, contract and end-to-end tests
├── artifacts/              # model/index outputs and reports; ignored as needed
└── docs/
    ├── ARCHITECTURE.md
    ├── DATA_CONTRACTS.md
    ├── DATA_DICTIONARY.md
    ├── AGENT_WORKFLOW.md
    ├── AUTOMATION_WORKFLOWS.md
    └── EVALUATION_REPORT.md
```

### 24.2 Repository access and environment

Existing project repository: `https://github.com/kanishkagupta88666/AgriIntel-AI` (access subject to repository visibility and authorization).

For an authorized collaborator without an existing checkout:

```bash
gh auth status
git clone https://github.com/kanishkagupta88666/AgriIntel-AI.git
cd AgriIntel-AI
git status --short
git log -1 --oneline
```

For the current development machine, use the existing checkout instead of cloning again. Check existing dependency and entry-point files before installing anything:

```bash
cd ~/Projects/AgriIntel-AI
git worktree list
git status --short
python3 --version
```

Verified Python setup (Python 3.11, macOS arm64):

```bash
brew install libomp uv
/opt/homebrew/bin/python3.11 -m venv .venv
uv pip sync --python .venv/bin/python --require-hashes requirements.lock
cp .env.example .env        # then add GEMINI_API_KEY; skip if .env already exists
```

Do not overwrite a working environment unnecessarily. Details: [docs/DEPENDENCIES.md](docs/DEPENDENCIES.md).

### 24.3 Configuration and execution contract

The actual launch/build/test commands are intentionally not guessed. After auditing the repository, replace the following execution contract with verified copy-paste commands, including a clean-room setup test.

| Order | Required operation | Expected output |
| ---: | --- | --- |
| 1 | Configure environment using the verified `.env.example` | Authorized runtime configuration; no secrets in Git |
| 2 | Generate or restore and validate the seeded commercial dataset | Parquet tables and generation/validation manifest |
| 3 | Acquire permitted public observations and documents | Source manifest, coverage and acquisition status |
| 4 | Build/publish silver and gold data | Versioned DuckDB/Parquet analytical snapshot |
| 5 | Train or restore verified models | Model artifacts, point-in-time predictions and evaluation |
| 6 | Build or restore retrieval index | Versioned BM25/vector index and source metadata |
| 7 | Start MCP server/client and verify discovery/calls | Real protocol trace and typed tool responses |
| 8 | Launch application | Three accessible workspaces |
| 9 | Start optional scheduler and Slack test integration | Persistent job and notification history |
| 10 | Run unit, integration and held-out evaluations | Measured test and benchmark report |

Typical configuration categories include data/artifact paths, authorized LLM API credentials and model ID, cache limits/TTL, scheduler timezone and enablement, and optional Slack webhook URL. Confirm exact variable names from the implementation; never expose secrets in examples. Public data API keys are optional unless a selected source requires them.

If the actual entry point is `app.py` and the relevant packages are installed, the conventional Streamlit launch is `python -m streamlit run app.py`. If the existing suite uses pytest, run `python -m pytest`. These are conditional examples, not verified launch instructions for the current checkout.

**Verified commands (2026-12-13):**

```bash
.venv/bin/python -m pytest tests -q -rxs     # 204 passed, 4 skipped; 175 passed where the downloaded files are present
.venv/bin/python scripts/gemini_smoke.py     # one live call; exits 2 if no key
.venv/bin/python -m validation.run --data-dir ../AgriIntel-Data/data/bronze/synthetic/dev   # exits 1: the dataset is not validated
```

To rebuild the dev data, run `.venv/bin/python -m pipelines.synthetic.generate --config config/generation/dev.json`. Verified in a clean clone: 274,500 rows, same build ID. It replaces the dev files and their manifest. There is no application to launch yet.

### 24.4 Proposed Makefile developer interface

These are **proposed targets, not verified working commands**. Implement thin wrappers around existing, tested entry points only after the repository audit. Do not force a unified package structure or rename working modules merely to add Make targets.

```bash
make setup
make data
make validate
make train
make index
make mcp
make app
make monitor
make test
make eval
make demo
```

| Target | Expected responsibility |
| --- | --- |
| `setup` | Install pinned dependencies in an isolated environment and check prerequisites. |
| `data` | Generate or restore data, ingest permitted sources and publish validated artifacts. |
| `validate` | Run schema, chronology, reconciliation and provenance checks. |
| `train` | Build point-in-time features, train or restore models and evaluate baselines. |
| `index` | Build or restore retrieval artifacts with source metadata. |
| `mcp` | Launch the actual protocol server using verified configuration. |
| `app` | Launch the independent dashboard and Copilot UI. |
| `monitor` | Run a single monitoring cycle or configured worker, with explicit mode and no unapproved Slack sends. |
| `test` | Execute automated unit, contract and integration tests. |
| `eval` | Run held-out evaluation and produce measured reports. |
| `demo` | Prepare the labeled demonstration snapshot and verify the vertical slice. |

Run a clean installation test in an isolated checkout/environment and document actual commands, versions and artifact acquisition. Add architecture decision records (ADRs) under `docs/adr/` when meaningful choices need recording, including context, alternatives, decision, consequences and status. The integration owner maintains the Makefile and shared dependency manifest; agents should not concurrently change them.


## 25. Development roadmap

**Gate status (2026-12-13):** P0.1 is complete and its plan is approved. Pull requests #1 to #4 are merged and the three agents are ready to start. P0.2 to P0.8 are not complete. P0, P1 and P2 are the order of work; every item is mandatory and tracked in the [traceability matrix](docs/TRACEABILITY.md).

**Next tasks:** Agent 1 fixes the dataset, builds the warehouse and exposes the metric service. Agent 2 builds hybrid search and the typed MCP and LangGraph interfaces. Agent 3 builds the chart engine, decision store and app shell. They then meet in one real investigation.

P0 is the complete business and technical decision loop, divided into **sequential integration gates**, not eight independent projects. Parallel work is allowed where contracts are agreed, but each gate must produce a runnable, testable integrated result. The existing code is the starting point; mark already verified components complete only after audit.

| Gate | Integrated deliverable | Exit evidence |
| --- | --- | --- |
| P0.1 | Repository audit and component verification | File/branch/artifact inventory, actual test status, blockers and agreed reuse plan. |
| P0.2 | Validated dataset, warehouse and shared metrics | Provenance, reconciled inventory, point-in-time data, independent metric fixtures and snapshot contract. |
| P0.3 | ML forecasts, risk predictions and impact ranking | Trained/restored artifacts, holdout baseline comparison, supported signal gate and deterministic ranking. |
| P0.4 | Working vertical slice: MCP, RAG, LangGraph and one live chart | Real tool discovery/calls, targeted retrieved evidence, typed graph route, evidence validation, chart from query data and initial playbook action. |
| P0.5 | Dashboard and complete Copilot visualization experience | Three-workspace navigation, shared scope, dashboard independent of LLM, live charts, evidence, follow-up context and export tests. |
| P0.6 | Commercial playbook, approvals and persistent outcomes | Feasibility, consent boundaries, transactional decisions, action state, simulated follow-up chart and restart persistence. |
| P0.7 | Monitoring, alerts and morning briefing | Scheduled or explicitly invoked worker, cache warming, top-three priorities, deduplication, alert history and safe failure fallback. |
| P0.8 | Integrated evaluation and demonstration readiness | Held-out ML/RAG/Copilot benchmark, actual trace, failures reported, complete closed-loop scenario and reproducible local setup. |
| P1 | Operational readiness, interoperability, performance and expanded scenarios | External MCP client test, Slack test delivery, hosted deployment where practical, historical replay, relevant competitive evidence and cold/warm benchmarks. |
| P2 | Advanced optimization, intervention simulation and scalability | Reviewed feedback-based ranking, explicit no-action scenario comparisons, optional five-million-record stress test and additional integrations. |

The commercial playbook is a dependency of the P0.4 vertical slice: use a minimal versioned action catalog for the first scenario, then complete the wider playbook and decision lifecycle at P0.6. Basic shared cache contracts, snapshot versioning and numerical validation start early; do not defer consistency to P1. The formal external MCP interoperability demonstration and expanded performance tuning remain P1, while genuine internal MCP calls are P0. Basic outcome tracking is mandatory in P0; advanced causal simulation remains P2.

### Scope and verification guardrails

- [ ] No disconnected generic RAG chatbot.
- [ ] No MCP server that the agents never actually invoke.
- [ ] No agents that only relay text without specialized tool-backed responsibilities.
- [ ] No trained predictions disconnected from commercial ranking and decisions.
- [ ] No hardcoded chart values or fabricated execution traces.
- [ ] No unvalidated or unsupported recommendation eligible for simulated execution.
- [ ] No claimed completion without reproducible tests and measured evidence.

Maintain the full approved scope, but prioritize one working vertical slice and expand only after its interfaces are verified. P0 and P1 are targets, not confirmed completion or guaranteed schedule.


## 26. Parallel development ownership

**Approved ownership (2026-12-13).** It replaces the split in the original table below, which is kept for its model strategy.

| Session | Worktree and branch | Scope |
| --- | --- | --- |
| Agent 1 | `AgriIntel-Data`, `feat/data-engineering` | Data engineering, ML, shared metrics, cache, SHAP, risk ranking |
| Agent 2 | `AgriIntel-RAG`, `feat/agentic-rag` | Hybrid RAG, MCP, LangGraph, playbook, evidence validation, AI evaluation |
| Agent 3 | `AgriIntel-Product`, `feat/product-engineering` | Streamlit, Plotly, Copilot UI, decisions, outcomes, automation |
| Integration lead | `AgriIntel-AI`, `main` | Contracts, dependencies, validator, documentation, merges |
| None (independent check) | `AgriIntel-ML`, `feat/ml-validation` | Validates Agent 1's builds; Agent 1 can't edit it |

Briefs and launch prompts: [launch plan](docs/plans/2026-12-13_parallel-launch.md). Interfaces: [INTERFACE_CONTRACTS.md](docs/INTERFACE_CONTRACTS.md). Reasons: [ADR 0002](docs/adr/0002-ownership-and-independent-validation.md).

| Development workstream | Primary ownership | Model strategy |
| --- | --- | --- |
| Data & backend | Data, warehouse, shared metrics, cache, operational storage, scheduler | Sonnet for routine engineering |
| ML & validation | Point-in-time features, models, risk ranking, feasibility and evaluation | Sonnet; Opus for complex design/debugging |
| GenAI & application | RAG, MCP client/server integration, LangGraph, Copilot, dashboard and chart UX | Sonnet; Opus selectively |

Use isolated Git worktrees and branches, agreed interface contracts and one integration owner. Avoid concurrent modifications to shared configuration, dependencies or specs. Merge verified changes through integration gates; ignored generated artifacts must be explicitly restored or regenerated. Update `PROGRESS.md` with actual commands, results, assumptions and blockers at each checkpoint. Development models are independent of the application's runtime LLM.

The main integration owner is responsible for shared schemas, contracts, dependency pins, Makefile, README/spec synchronization, merge approval and release evidence. Assign the owner explicitly before parallel edits (the project lead by default, not an additional autonomous coding agent). Each workstream uses its existing isolated worktree; merge only at agreed integration gates after contract and regression tests. Use Sonnet for routine implementation and reserve Opus for complex design or debugging; actual available model aliases should be checked in each session.

At each gate, record the following in `PROGRESS.md` or a linked checkpoint report: gate ID, owner and branch/commit; scope and changed interfaces; commands executed; actual test counts and artifact locations; data/model/index versions; dependency or architecture decisions; blockers, assumptions and next handoff. Report unverified work as such. The integration owner resolves conflicting file edits and documents any approved scope change before agents proceed.


## 27. Five-minute demonstration

The demonstration is a target plan for the AGCO interview; it is not a claim that these features already work. Use one fixed, clearly labeled simulated dataset snapshot and one commercial scenario. Keep the dashboard and Copilot live, with a verified local fallback and measured results available for inspection.

| Time | Focus | Demonstration |
| --- | --- | --- |
| 0:00–0:30 | Business problem | Explain the need for proactive commercial decision intelligence and disclose simulated enterprise data. |
| 0:30–1:20 | Command Center | Show regional KPIs, actual/target/forecast trends and top three commercial priorities; select an at-risk dealer. |
| 1:20–2:50 | Live agentic investigation | Query through MCP, show trained ML prediction and SHAP, targeted RAG citations, three-agent routing and dynamic Plotly chart with hover. |
| 2:50–3:40 | Commercial recommendation | Select a feasible or explicitly conditional playbook action, show cost/consent checks and record a human decision. |
| 3:40–4:20 | Decision and outcome tracking | Show the persisted decision and a labeled historical replay or simulated follow-up outcome; distinguish observed change from causal uplift. |
| 4:20–5:00 | Engineering differentiators | Explain shared metrics, genuine MCP interoperability, evaluation results and measured performance with limitations. |

Prepare a clean startup and run the entire scenario before the demonstration. A short captured execution trace or recorded run is a fallback only; label it as recorded, never as live execution. If an external MCP client or hosted deployment is not verified, disclose that and show only the actual tested integration. A director-facing explanation emphasizes financial priorities, decisions and outcomes; a technical explanation exposes real ML, MCP, RAG, LangGraph and evaluation details.


## 28. Security, limitations, sources and licensing

### Safety and operational boundaries

- Use synthetic identities and authorized public information only. No real customer or dealer PII, confidential policies or employer datasets.
- Parameterize analytical tools, validate filters and cap query scope, duration and returned records. Keep reads separate from human-authorized simulated decision writes.
- Treat retrieved documents and user input as untrusted; prevent prompt injection from overriding tool or approval boundaries.
- Store credentials through environment variables or a secret manager. Ignore `.env`, virtual environments, caches, raw data and large generated artifacts as appropriate. Review licensing before publishing files, and sanitize traces/logs.
- No autonomous inventory movement, actual customer outreach, target changes, financial commitments or CRM updates. Recommendations and approvals are advisory/simulated.
- Record versions, provenance, uncertainty and data freshness. Show explicit failure, missing-data and abstention states. Do not represent a synthetic-data model as validated on AGCO operations.

### Known limitations

**Data readiness (2026-12-16, generator 2.0):** the candidate is synthetic and unpublished. Known gaps: no Deere, CNH or other competitor sources and national-only public series (G-11, G-12); county codes are synthetic (G-19); NASS Quick Stats needs a free API key that is not configured, and the AEM monthly history is paywalled; the public raw files listed in the manifests are not on this machine, so their hashes could not be re-verified here; stockout losses are not flagged separately from other lost opportunities (no lost-reason field); about 69% of next-quarter retail sales already sit in an open opportunity at the origin, a consequence of a 74-day median won cycle that is a design assumption without a cited benchmark; target-miss base rates move from about 77 to 80% in the 2023 training period to 42 to 51% in the test period because the targets are backward-looking and the scripted macro path changes regime; the S7 anomaly labels are findable only partly by a simple rule (1 of 3), and farm-size concentration is extreme at the top (see section 8.1). Details: [readiness report](docs/DATA_READINESS_REPORT.md).

Synthetic commercial data embeds the simulator's assumptions; good holdout results do not prove real-world generalization. Public macro and industry figures may be lagged, revised or incompatible across companies, and cannot establish dealer-level causation. A historical snapshot is not a live business feed. Before/after simulated outcomes do not establish intervention uplift without a suitable comparison. A local prototype has resource and availability constraints; performance goals, interoperability, hosted deployment and actual notification delivery require testing. Implementation status and measured results are limited to the dated audit tables near the top and in section 22.3; no model benchmark or production readiness is asserted.

### Public source entry points

These are starting points for authorized acquisition, not a list of already downloaded or validated documents. The ingestion manifest must retain exact source URLs, release dates and access/usage notes for every item actually used.

- AGCO Investor Relations: <https://investors.agcocorp.com/>
- Fendt: <https://www.fendt.com/>
- Massey Ferguson: <https://www.masseyferguson.com/>
- USDA National Agricultural Statistics Service: <https://www.nass.usda.gov/>
- USDA Economic Research Service: <https://www.ers.usda.gov/>
- FRED Federal Funds Rate: <https://fred.stlouisfed.org/series/FEDFUNDS>
- Association of Equipment Manufacturers: <https://www.aem.org/>
- US Drought Monitor: <https://droughtmonitor.unl.edu/>
- Deere & Company Investor Relations: <https://investor.deere.com/>
- CNH Investor Relations: <https://www.cnh.com/>
- Model Context Protocol: <https://modelcontextprotocol.io/>

No repository license is assumed. Verify existing license terms before making the project or its artifacts public. Third-party trademarks and copyrighted documents remain subject to their respective owners' rights.

---

**Author:** Kanishka Gupta · Independent portfolio project
