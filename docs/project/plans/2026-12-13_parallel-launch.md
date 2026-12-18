# Parallel launch plan: first vertical slice
Status: **approved; pull requests #1 to #4 merged and worktrees ready on 2026-12-13.** Deadline: demonstration-ready on 2026-12-17.

**Scope:** all of README v2.0 is mandatory. P0, P1 and P2 set the order only. [TRACEABILITY.md](../../architecture/TRACEABILITY.md) lists every requirement with its owner, evidence and blocker.

**Question the slice answers:** Which dealerships are likely to miss their sales targets, why, and what should management do?

## Ownership
| Session | Worktree and branch | Owns (only these paths) |
|---|---|---|
| Agent 1: Data and ML (Sonnet) | `AgriIntel-Data`, `feat/data-engineering` | `config/generation/`, `config/models.json`, `pipelines/synthetic/`, `pipelines/gold/`, `database/`, `services/metrics.py`, `services/cache.py`, `models/`, `docs/ml/ML_METHODOLOGY.md`, matching tests |
| Agent 2: Agentic AI (Sonnet) | `AgriIntel-RAG`, `feat/agentic-rag` | `pipelines/public_data/`, `data/manifests/`, `rag/`, `mcp_server/`, `agents/`, `config/playbook.json`, `evaluation/`, `docs/rag/`, matching tests |
| Agent 3: Product (Sonnet) | **New:** `AgriIntel-Product`, `feat/product-engineering` | `app.py`, `ui/`, `services/ops_store.py`, `automation/`, `.streamlit/`, `tests/e2e/`, matching tests |
| Integration lead (Opus, on demand) | `AgriIntel-AI`, `main`; `AgriIntel-ML` for independent validation | `contracts/`, `validation/`, `tests/independent_validation/`, `scripts/`, `.claude/`, requirements files, Makefile, specs, README reconciliation, PROGRESS, CHANGELOG, merges |

- **Why a new Product worktree:** no dashboard, UI, action store or Slack code exists on any branch. Putting it in the ML or RAG worktree would mix two owners in one branch. It should branch from `main` after the three merges.
- **Why ML moves into the Data worktree:** one session can't work in two checkouts at once, and the models need the new snapshot straight away.
- **`AgriIntel-ML` and `feat/ml-validation` are kept, not deleted.** The lead uses that checkout to validate Agent 1's builds. Agent 1 runs the validator but may not edit it ([ADR 0002](../../architecture/adr/0002-ownership-and-independent-validation.md)).
- **Numbering changed:** "Agent 1/2/3" in `docs/ml/` and `docs/rag/` mean the old data, ML and RAG streams.

## Setup (done by the integration lead, 2026-12-13)
- Pull requests #1 to #4 merged with merge commits. All five worktrees are on the integrated baseline, each with an environment built from `requirements.lock`.
- Shared folder: `~/Projects/AgriIntel-AI/data`, empty until Agent 1 publishes.
- **Key access:** only `AgriIntel-RAG` links to the `.env` file in the main checkout. Agents 1 and 3 don't need the key in session 1. Agent 3 gets a link in session 2, when the app calls `investigate()`.

## First slice, and what follows it
The right-hand column is mandatory work that comes after the slice.

| Link | First slice | Then |
|---|---|---|
| Dataset and metrics | Corrected dev build, then interview scale; DuckDB snapshot; 3 metric functions | Full marts, cache tuning |
| ML | Dealer 3-month miss risk: logistic vs XGBoost. Dealer 3-month revenue forecast: seasonal naive vs XGBoost. SHAP | Propensity models, anomaly detection |
| Impact ranking | Rank by projected shortfall in USD, with risk probability shown beside it | Cost and urgency weighting |
| MCP | 7 tools over stdio | Other 4 tools, external client (P1) |
| RAG | Hybrid search over the 21 cached documents, with date filters | Larger corpus, reranker |
| LangGraph | Three agents, all routes, deterministic validator, abstention | Single-agent comparison |
| Playbook | ACT-03 and ACT-10 | ACT-01, 02, 04 to 09 |
| Chart | Actual vs target vs forecast line, with hover | Other chart types |
| Human review | Approve, reject, modify or defer, saved in SQLite | Outcome tracking (P0.6) |

**Scope gap found:** `docs/ml/ML_METHODOLOGY.md` section 3 forecasts *units by territory and family*. Ranking dealers by money at risk needs a *dealer-level revenue forecast*, so Agent 1 must add it.

## Agent briefs
Rules for all three:
- Read `CLAUDE.md`, `docs/architecture/INTERFACE_CONTRACTS.md` and this file first.
- The design is approved: implement test-first, without a new design or brainstorming phase, and don't spawn other agents.
- Edit only the paths you own. If a contract or the validator must change, stop and ask the integration lead.
- Run the `agriintel-gate` skill, targeted level, before each commit.
- Import shared types from `contracts/models.py`.
- Check current library docs with Context7 before using DuckDB, FastMCP, LangGraph, Streamlit, XGBoost or Gemini APIs. The pinned versions are new. Two traps already found: DuckDB 2.0 relations have no `fetchone()`, and a `genai.Client()` that isn't kept in a variable closes before its request is sent.
- Test fixtures are invented data: name them `fixture_*`, keep them under `tests/`, and never load them from application code.
- Never hardcode metrics, invent results or print secrets. Label synthetic data.
- After each numbered task: run the gate, commit, check for secrets, then push your own feature branch (`git push origin HEAD`). Never merge, force-push or push to `main`.
- Every session delivers implementation, tests that ran, commercial and technical findings, folder and partition documentation, README updates for your sections, and a session report.
- Finish with a session report in `docs/sessions/` listing real commands and results.

**Session 1 is tasks 1 to 3 for every agent.** The lead then integrates, and session 2 covers tasks 4 and 5, where the three streams meet in one real investigation.

### Agent 1: Data and ML
1. **Make the dev dataset pass the independent validator.**
   - C0.3: add transfers that rebalance stock, with realistic holding periods before sale, and the `days_at_dealer` column. Keep inventory reconciled. Put the transfer settings in `config/generation/`. Test that some transferred units appear in the receiving dealer's weekly stock.
   - Fix the event logic itself. Never filter, shift or patch records after generation to satisfy a check.
   - C0.2: give each unit one persistent usage rate so hours rise with age. **Don't remove** the `xfail` marker on `test_engine_hours_never_decrease_for_a_unit`. The strict marker turns the test red once the fix works; report that, and the lead removes the marker after confirming the pass.
   - C0.3 to C0.5: add the manifest keys, including `forecast_horizon_months`, and targets for every horizon month. Write a failing test first.
   - Raise `GENERATOR_VERSION`, so the build ID changes.
   - *Done when* all tests pass, and `.venv/bin/python -m validation.run` exits 0 with default limits on the dev build **and on builds from at least two other seeds** (for example 7 and 2026), **without any edit under `validation/`**. Today the validator fails 4 checks on the dev build. Then measure miss rates and attainment again and report what changed.
2. **Publish the first snapshot from dev.** Build `warehouse.duckdb` and `active.json` (C2). Keep an `is_historical_receipt` flag on the shipment fact. Follow the publishing rules in C1. *Done when* row counts match the Parquet files, and rows, bytes, build time and peak memory are recorded. **Don't generate the interview profile in session 1.**
3. **Metric service.** `get_sales_metrics`, `get_dealer_performance`, `get_inventory_health` (C4). *Done when* results match independently written SQL fixtures, zero or missing targets return null, and wholesale revenue equals `in_period_wholesale_usd`. **Stop and tell the lead: Agents 2 and 3 are waiting for it.**

   *Session 2 starts here. First generate and validate the interview profile once, only if the lead confirms that dev passes. Never pad rows to hit planning counts.*
4. **Risk and forecast models.** Point-in-time dealer-month features; use the splits in `validation/leakage.py`. Logistic vs XGBoost for risk; seasonal naive vs XGBoost for dealer revenue. *Done when* truncation-invariance checks pass and test metrics with row counts and both baselines are saved. Keep the simpler model if XGBoost doesn't win.
5. **Explain and rank.** `predict_dealer_risk`, `explain_prediction`, `rank_risks`. *Done when* SHAP values add up to the model margin within 1e-4, and shortfall equals max(target − forecast, 0).

### Agent 2: Agentic AI
1. **Retrieval.** Chunk the 21 cached documents; build BM25, BGE vectors and rank fusion, with filters applied before ranking (C6). *Done when* tests prove that documents dated after `knowledge_as_of` are never returned and undated ones are flagged.
2. **Retrieval evaluation.** Also record retrieval latency. At least 25 hand-written questions, including unanswerable ones. *Done when* Recall@5 and MRR are reported for BM25, vector and hybrid, whichever wins.
3. **Typed MCP and LangGraph interfaces.** A FastMCP stdio server and client (C5) exposing `search_knowledge`; `InvestigationState`; and a graph that runs the knowledge-only and abstain routes end to end through `investigate()` (C7). Register metric tools only once the real service exists, with no stand-ins. *Done when* a test starts the server as a separate process, lists the tools and calls one, and the run without an API key is labelled `deterministic_fallback`. Record MCP tool latency and at least 10 live Gemini calls, cold and warm, so the slow first sample is understood early.

   *Session 2 starts here, with Agent 1's metric tools.*
4. **Metric tools and playbook.** Wrap the C4 functions, and add `evaluate_action` for ACT-03 and ACT-10 (C10). *Done when* the MCP result equals the direct service result, and missing prerequisites return `conditional` or `infeasible`, never `verified`.
5. **Full workflow:** all three agents, evidence validator, at most 2 retries. *Done when* tests cover all four routes, and every number in an answer traces to an `evidence_id`. 
   - **Measure, with sample sizes:** cold and warm Gemini latency, time to first token, tokens and estimated cost with dated prices; then latency per agent, MCP tool and retrieval call, and end to end; cache effect; single-agent against three-agent.
   - Compare `gemini-3.8-flash` with a Flash-Lite model. The only figure so far is one 21.9 s call, which is not a benchmark.
   - Speed up by removing duplicate calls, retrievals and computations. Never by dropping a capability or replacing live answers with mocks.

### Agent 3: Product
1. **Chart engine** (C8): actual/target/forecast line and ranked bar. *Done when* tests compare plotted values with the source `ToolResult`, and bad columns, mixed builds and empty data are handled explicitly.
2. **Decision store** (C9). *Done when* tests cover duplicate request IDs, illegal transitions and persistence after restart.
3. **App shell and contract-compatible components:** three workspaces, shared filters, as-of date, prototype disclosure, KPI row, trend, priorities list, and the Copilot and review panels, all taking `contracts/models.py` types. Until a snapshot or `investigate()` exists, the running app shows "no snapshot published" or "Copilot not available", never sample numbers. *Done when* component tests pass with labelled fixtures, and a test proves the app loads no fixture.

   *Session 2 starts here, with the real snapshot and Copilot.*
4. **Connect real data:** the Command Center reads the metric service and the Copilot calls `investigate()`, showing the answer, chart, citations, `mode` and a collapsed trace. *Done when* KPIs match direct service calls, the dashboard works with no LLM key, and selecting a dealer carries its scope across.
5. **End-to-end test:** recommendation to saved decision. *Done when* a browser test completes dashboard → dealer → investigation → chart → decision, and the decision survives an app restart.

## Data quality and answerability extension (added 2026-12-15, approved by the project lead)
Source: [DATA_QUALITY_AUDIT.md](../../data/DATA_QUALITY_AUDIT.md) (gaps G-01 to G-24), [DATA_QUESTION_COVERAGE.md](../../data/DATA_QUESTION_COVERAGE.md) (136 questions), [ADR 0004](../../architecture/adr/0004-governed-commercial-query-coverage.md). Traceability rows DQ-01 to DQ-14.

**Timing:** nothing here interrupts a running session. The lead hands these over at each agent's next session boundary. Nothing is removed from README v2.0 scope; the 50-question Copilot benchmark stays.

**Rules for every generator change (Agent 1):**
- Fix realism for its own sake, never to move a model metric.
- No label may be a deterministic function of the features that predict it: every outcome keeps its own random draw.
- Each material change raises `GENERATOR_VERSION`, records its assumption in the audit's section 2.2, and re-runs validation on three seeds, the audit and reconciliation.
- Re-report miss rates per split whichever way they move. Never balance the dataset artificially.

**Verification commands** (from the worktree root, on each build):
```bash
.venv/bin/python -m validation.run --data-dir <build>          # exit 0, 0 fail
.venv/bin/python -m validation.reconcile --data-dir <build>    # "passed": true
.venv/bin/python -m validation.dataset_audit --data-dir <build> --report artifacts/evaluation/data_audit/audit_<build_id>.json
```

### Lead (done 2026-12-15 on `docs/data-quality-audit`, PR #13)
G-10 macro truncation and table classification; G-22 validator now covers upgrades and the macro table (208 checks); G-16 evidence states in `contracts/models.py`; V-02 and V-03 interview seeds 7 and 2026 with reconciliation; ADR 0004; scenario S3.

### Agent 1: Data and ML
| ID | Task | Depends on | Done when |
|---|---|---|---|
| A1-DQ1 | Adopt G-16: metric service returns `availability="undefined"` or `"missing"` for null ratios, and `freshness` plus `snapshot_published_at` from `active.json` | PR #13 merged | Service tests: a $0 target gives `undefined` with no value; a result from a non-active build is not `is_current` |
| A1-DQ2 | M-11 dealer-risk evaluation hardening | Feature tables | Per-split prevalence, per-year metrics, baselines "trailing 3-month attainment" and "target ÷ last year's window", calibration fitted on validation only. Every macro or market feature passes `check_truncation_invariance` on the real build **before** it is used in training |
| A1-DQ3 | M-12 sample sizes and class balance for every model | Feature tables | Audit section 6 table completed |
| A1-DQ4 | G-14 macro path, shocks and supply settings in configuration | — | Default configuration reproduces the 1a.2 build exactly; S1, S2, S8 configurations exist |
| A1-DQ5 | Utilization variability (R1): engine hours vary by season and year around each unit's rate, and stay non-decreasing | A1-DQ4 | Within-unit CV of hours per year > 0.05 (currently 0.0001); validator engine-hour check passes |
| A1-DQ6 | Service and condition (R2): service and repair hazard rise with age and hours; parts demand follows service and condition | A1-DQ5 | Correlation of service rate with age > 0.2; parts per unit-year rises with age band |
| A1-DQ7 | Replacement (G-03): trade-in and replacement hazard depend on age, hours, farm size and crop cycle, with noise | A1-DQ5 | Traded-in units under 1 year old < 1%; replacement hazard rises with age in the audit |
| A1-DQ8 | Purchase cycle and win-back (G-04): customer purchase interval; churn hazard tied to service gaps and engagement | A1-DQ6 | Median repeat interval in years, not days; churn correlated with service recency |
| A1-DQ9 | PTx (G-07): uptake depends on crop, acres, existing PTx and engagement; compatibility unknowns kept | — | Uptake differs by crop at equal fleet size |
| A1-DQ10 | Financing (G-06): simulated offer and rate on opportunities; affordability affects conversion | A1-DQ4 | Conversion responds to rate within segments; finance flag no longer independent of customer size |
| A1-DQ11 | CRM paths (G-05) and engagement events (G-01) | A1-DQ8 | Won paths vary; stall durations differ between won and lost; `crm_activity` table validated (lead adds checks) |
| A1-DQ12 | Costs (G-09), allocation (G-17), real supply limits (G-23) | A1-DQ4 | Labelled synthetic cost tables; S3 rerun lowers units sold |
| A1-DQ13 | Q-01 charts and segment summaries from the audit JSON; public benchmark comparisons only where the public source is cached | Each realism change | Charts regenerated from `dataset_audit.py` output; every benchmark cites a manifest row |
| A1-DQ14 | Scenario builds S1, S2, S4, S6 to S8 | A1-DQ4, G-15 | Each build validated by the lead against section 9 criteria |
| A1-DQ15 | Publish the interview snapshot | — | **Done** (PR #14); lead's V-01 passed |

### Agent 2: Agentic AI
| ID | Task | Depends on | Done when |
|---|---|---|---|
| A2-DQ1 | G-13 undated documents | — | Undated documents are excluded at any `knowledge_as_of` before their retrieval date. Tests: future-dated document never returned; undated document excluded at a historical date and flagged at the current date; a request for unavailable competitor information abstains |
| A2-DQ2 | G-12 Deere and CNH: 10-K and quarterly releases for the same periods as the AGCO documents, with manifest rows and checksums | — | `public_documents.csv` lists them with publication dates; CMP-02 is answerable with citations |
| A2-DQ3 | G-24 / G-11 release dates and vintages: recover each source's verified release date (FRED ALFRED vintages, ERS and NASS release calendars, the USDM weekly schedule); otherwise leave null | Project lead: FRED and NASS keys if needed | No invented date; each recovered date cites its source; rows without one stay excluded from strict features |
| A2-DQ4 | G-24 regional observations: state-level USDM drought and NASS state prices or acreage, labelled by geography | A2-DQ3 | GEO-06 answerable at state level; national series never shown as regional |
| A2-DQ5 | Adopt G-16 in tools; `simulate_scenario` returns `scenario_estimate` | PR #13 | Tool tests for missing, scenario and stale states |
| A2-DQ6 | ADR 0004 tools: `query_metrics`, `find_growth_opportunities`, `get_action_outcomes` | A1 metric registry and opportunity mart; A3 C9 read | The 21 mapped questions answer or abstain correctly; no tool accepts SQL text |
| A2-DQ7 | A-14 answerability benchmark over the 136 questions, scored on the 8 readiness dimensions; kept separate from the held-out 50 | A2-DQ6 | Each status-A answer equals the lead's SQL; each status-D question abstains with the right reason |

### Agent 3: Product
| ID | Task | Depends on | Done when |
|---|---|---|---|
| A3-DQ1 | Data Health and Provenance panel, extending the manifest-based health panel on `feat/product-engineering`: build ID, publication time, snapshot age, validator result, synthetic/public labels, sources with release-date status | PR #13 | Panel values equal the manifest and validator report |
| A3-DQ2 | Evidence states in the UI | A1-DQ1, A2-DQ5 | Null renders "not available", never 0; predictions and scenarios are labelled; a stale-snapshot test shows the banner |
| A3-DQ3 | Chart checks for the readiness matrix | A2-DQ7 | Plotted values equal the `ToolResult` for every question with a chart |

## Launch prompts
Session 1. Run each command in its own terminal; the prompt is included. Keep the prompt before `--add-dir`, which would otherwise read the prompt as another directory.

**Agent 1**
```bash
cd ~/Projects/AgriIntel-Data && AGRIINTEL_DATA_ROOT=~/Projects/AgriIntel-AI/data claude "You are Agent 1, Data Engineering and ML, for AgriIntel AI. Read CLAUDE.md, docs/architecture/INTERFACE_CONTRACTS.md, docs/architecture/TRACEABILITY.md and docs/project/plans/2026-12-13_parallel-launch.md, then complete tasks 1 to 3 of the Agent 1 brief, in order. Follow the rules for all agents, run the agriintel-gate skill before each commit and push your feature branch after each task. Fix the generator logic, never the validator or the generated records. Do not generate the interview profile until the dev build passes validation. Stop after task 3 with a session report." --model sonnet --name agent1-data --add-dir ~/Projects/AgriIntel-AI/data
```

**Agent 2**
```bash
cd ~/Projects/AgriIntel-RAG && AGRIINTEL_DATA_ROOT=~/Projects/AgriIntel-AI/data claude "You are Agent 2, RAG, MCP and LangGraph, for AgriIntel AI. Read CLAUDE.md, docs/architecture/INTERFACE_CONTRACTS.md, docs/architecture/TRACEABILITY.md and docs/project/plans/2026-12-13_parallel-launch.md, then complete tasks 1 to 3 of the Agent 2 brief, in order. Follow the rules for all agents, run the agriintel-gate skill before each commit and push your feature branch after each task. Do not wait for the warehouse, do not create stand-in metric tools, and never substitute mock responses for live AI results. Stop after task 3 with a session report." --model sonnet --name agent2-rag --add-dir ~/Projects/AgriIntel-AI/data
```

**Agent 3**
```bash
cd ~/Projects/AgriIntel-Product && AGRIINTEL_DATA_ROOT=~/Projects/AgriIntel-AI/data claude "You are Agent 3, Product Engineering, Visualization and Commercial Decisions, for AgriIntel AI. Read CLAUDE.md, docs/architecture/INTERFACE_CONTRACTS.md, docs/architecture/TRACEABILITY.md and docs/project/plans/2026-12-13_parallel-launch.md, then complete tasks 1 to 3 of the Agent 3 brief, in order. Follow the rules for all agents, run the agriintel-gate skill before each commit and push your feature branch after each task. Build against contracts/models.py. Use fixtures only inside tests; the running app must show empty states until real data exists. Stop after task 3 with a session report." --model sonnet --name agent3-product --add-dir ~/Projects/AgriIntel-AI/data
```

## Push and pull request sequence
Merge commits only: squash or rebase merges would replace the recorded checkpoints.

| Order | Pull request | Branch | State |
|---|---|---|---|
| 1 | [#1](https://github.com/kanishkagupta88666/AgriIntel-AI/pull/1) | `docs/p0.1-audit` | Merged, `22cef18` |
| 2 | [#2](https://github.com/kanishkagupta88666/AgriIntel-AI/pull/2) | `feat/ml-validation` | Merged, `03ebdf8` |
| 3 | [#3](https://github.com/kanishkagupta88666/AgriIntel-AI/pull/3) | `feat/data-engineering` | Merged, `5ddf41f` |
| 4 | [#4](https://github.com/kanishkagupta88666/AgriIntel-AI/pull/4) | `feat/agentic-rag` | Merged, `d205161` |
| 5 | [#5](https://github.com/kanishkagupta88666/AgriIntel-AI/pull/5) | `docs/integration-baseline` | This documentation |
| 6 | [#6](https://github.com/kanishkagupta88666/AgriIntel-AI/pull/6) | `feat/ml-validation` | Merged 2026-12-15, `581099f` |

## Schedule
| Date | Target | Finish next if it slips |
|---|---|---|
| Sun 13 Dec | Merges and session 1: validated dev snapshot and metric service; retrieval and MCP; chart engine, decision store and app shell | App shell polish |
| Mon 14 Dec | Session 2: interview build, models, MCP, LangGraph, Copilot: **vertical slice working (P0.4)** | XGBoost tuning, interview-scale build |
| Tue 15 Dec | Full dashboard, wider playbook, outcomes (P0.5, P0.6) | Extra chart types, ACT-04 to ACT-09 |
| Wed 16 Dec | Monitoring, scheduler, briefing and Slack (P0.7), evaluation (P0.8); **demo snapshot frozen in the evening** | Live Slack delivery, single-agent comparison |
| Thu 17 Dec | Rehearsal, fixes, demonstration | None |
| After 17 Dec | Whatever TRACEABILITY.md still lists, in gate order | |
