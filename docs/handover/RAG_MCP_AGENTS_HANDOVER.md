# RAG, MCP and LangGraph handover

> **Historical record.** The RAG, MCP and agent work is integrated and deployed. Its corrections are not independently retested. Current state: [final handover](FINAL_PROJECT_HANDOVER.md).

## Current: [intelligence backend handover](INTELLIGENCE_BACKEND_HANDOVER.md) (2026-12-17)

## P0.4 remediation · 2026-12-17 (superseded where it differs from the current handover)

Branch `fix/p04-remediation`. Status per finding and retest steps: [P04_REMEDIATION_STATUS.md](../rag/P04_REMEDIATION_STATUS.md). Product items: [P04_PRODUCT_HANDOFF.md](P04_PRODUCT_HANDOFF.md). Demo: `AGRIINTEL_RUNTIME=<runtime> AGRIINTEL_DATA_ROOT=<private v2 root> python -m evaluation.demo_journeys` (`--offline` avoids model calls). Current index: `idx_43f1ae99b483`, private roots only.

## P0.4 checkpoint · 2026-12-17 (earlier slice)

**In plain English:** a manager's question about the riskiest dealer is now answered on the approved v2 data through real MCP calls, with the figures checked, or the system says it could not answer. It has not been independently verified.

| Item | Value |
|---|---|
| Branch | `integrate/p04-agentic-slice` (merge of `feat/agentic-rag` and product `2fd1a3e`) |
| Pairing | runtime `5972952`, build `syn-interview-s42-v2.0-3a0ed2a85d`, models `s42-v2-a3ef88e10f7e`, mart `marts-3a0ed2a85d-3dbd6594` |
| Index | `idx_d09a91205477` (27 documents, 2,635 chunks), in `logs/p04-v2-root/`, git-ignored and rebuildable |
| Model | `gemini-3.1-flash-lite`, default |
| Tests | 473 passed, 15 skipped; the 2 v2 tests pass with `AGRIINTEL_V2_RUNTIME` and `AGRIINTEL_V2_ROOT` |

**Run:**
```bash
RT=~/Projects/AgriIntel-Approved-Runtime
WH=~/Projects/AgriIntel-AI/data/candidates/schema-v2/syn-interview-s42-v2.0-3a0ed2a85d/warehouse.duckdb
.venv/bin/python -m mcp_server.v2_root $RT $WH
export AGRIINTEL_DATA_ROOT=$PWD/logs/p04-v2-root
.venv/bin/python -m rag.build
AGRIINTEL_RUNTIME=$RT .venv/bin/python -m evaluation.v2_investigation
```
Repository tests need `AGRIINTEL_DATA_ROOT=~/Projects/AgriIntel-AI/data` and no `AGRIINTEL_RUNTIME`.

**Next, in order:** independent verification of this slice; wrap the four approved services, then the ADR 0004 tools; external MCP client; benchmarks with independent ground truth; remaining playbook actions.

---

**In plain English:** the Copilot backend works end to end on synthetic sales data and 27 real public documents: it retrieves passages, calls eight tools through a real MCP server, runs three agents, and checks every number and citation before answering. It is not finished (4 of the 11 required tools and 8 of the 10 playbook actions are missing, and neither newer benchmark has been run), and none of it has been independently verified. RAG and agent implementation is paused; this document is a review, not new work.

## 0. Snapshot of the state
| Item | Value |
|---|---|
| Worktree / branch | `~/Projects/AgriIntel-RAG` / `feat/agentic-rag` |
| Code commit reviewed | `eae6c82` (this document is committed on top; no code changed) |
| Relation to `main` | `origin/main` `fe6cf4b`: branch is 13 commits ahead, 10 behind. **Not merged into `main`** |
| Owner paths | `pipelines/public_data/`, `data/manifests/`, `rag/`, `mcp_server/`, `agents/`, `config/playbook.json`, `evaluation/`, `docs/rag/`, matching tests |
| Index | `idx_1360bcb78f03`: 27 documents, 2,065 chunks, 384 dimensions. SHA-256 prefixes: `chunks.parquet` `1931f85f1d839a72`, `embeddings.npy` `37ac4c124a5259a6`, `meta.json` `e35a6773c2c494ff` |
| Embedding model | `BAAI/bge-small-en-v1.5`, cached revision `5c38ec7c405e` |
| Data snapshot | `syn-interview-s42-v1a.2-00e438b8bd`, as of 2026-10-31. **Provisional**: a `v2.0` candidate set has since been approved for ML development and this branch has not been run against it |
| Models used | `risk-logistic-00e438b8bd-4a2e6753`, `forecast-xgboost-00e438b8bd-8adcfd4e` (owned by the ML workstream) |
| Playbook | `config/playbook.json` version `0.1.0`, synthetic sample policy |
| Libraries | fastmcp 4.2.9, mcp 2.3.0, langgraph 1.3.3, google-genai 3.9.0, sentence-transformers 6.3.0, rank-bm25 0.2.2, pydantic 2.14.4, numpy 2.4.6 |
| Tests at this review | `pytest tests`: **286 passed, 1 failed** (see R-19). `uv pip check`: compatible |

**Sources read:** README (my sections and requirement sections), `docs/project/PROJECT_SPEC.md`, `docs/project/IMPLEMENTATION_PLAN.md`, `CLAUDE.md`, `docs/architecture/TRACEABILITY.md`, the launch plan, my three session reports and `docs/rag/`, all code under `rag/`, `agents/`, `mcp_server/`, and documents on unmerged branches read with `git show`. **`AGENTS.md` does not exist on any branch.**

**Verification levels used below:** *Tested* = covered by automated tests written by the implementer. *Measured* = a result file exists. *Independently verified* = checked by someone other than the implementer. **No requirement here is independently verified**: no review or verification report for this branch's code was found on any fetched branch. The project owner accepted session 1, which is acceptance, not verification.

## 1. Corrections to earlier reports
1. **G-21 is defined.** I said the text was not in the repository. It is on `origin/main`: `docs/architecture/adr/0004-governed-commercial-query-coverage.md`. I had not looked beyond my branch.
2. **The 136-question matrix is on `origin/main`** (`docs/data/DATA_QUESTION_COVERAGE.md`), with my follow-up tasks A2-DQ1 to A2-DQ7 in the launch plan.
3. **A 50-question file exists** on unmerged branches: `evaluation/independent_50_questions.json` (`copilot-independent-v1`, published 2026-12-16, e.g. `origin/integrate/verified-handover`). It has question text, capability and answer type, **no expected answers**. I opened two of its questions to see the format; nothing was tuned against it.
4. **Services for the four "missing" tools exist**, on the unmerged `origin/feat/data-engineering` (`d2067d1`): `services/commercial.py` (`forecast_demand`, `compare_dealers`, `get_crm_stage_metrics`) and `services/opportunities.py` (`find_trade_candidates`, `simulate_scenario`, `list_growth_opportunities`, others). The lead's latest report says the P0.3 ML readiness gate is **not approved**, so they are not usable yet.
5. **"Hybrid retrieval wins"** (session 1) was not reproduced on held-out questions (section 3).
6. The component READMEs for `rag/`, `mcp_server/` and `agents/` described the session-1 state; they are corrected in this checkpoint.

## 2. Architecture
```
question + Scope
  -> agents.router (keyword rules; no model)
  -> LangGraph: route -> query -> context -> recommend -> answer -> validate -> finalize
                              \-> MCP client --stdio--> mcp_server.server (one shared process)
                                                          |-> rag.search (BM25 + BGE, rank fusion)
                                                          |-> services.metrics (read-only snapshot, models)
                                                          |-> agents.playbook (synthetic rules)
  -> InvestigationResult (answer, evidence, passages, tool results, chart spec, recommendation, trace, mode)
```

### 2.1 Sources
| Kind | What | Detail |
|---|---|---|
| Public documents (indexed) | 27: AGCO 3 annual reports and 5 earnings releases; Deere 3 filings; CNH 3 filings; 2 USDA reports; 3 Purdue barometer pages; 8 Fendt, Massey Ferguson and Precision Planting pages | Manifest with URL, publication date, retrieval time, checksum: `data/manifests/public_documents.csv`. The 8 product pages state no date |
| Public market series (not used by any agent or tool) | 2,794 observations | `pipelines/public_data/fetch_market_data.py`; see `docs/rag/PUBLIC_DATA_AND_CORPUS.md` |
| Synthetic policy | `config/playbook.json` only | No simulated policy documents exist or are indexed |
| Synthetic enterprise data | Reached only through `services.metrics` | Never indexed as text |

### 2.2 Processing and indexing
- Cached text per document -> 250-word windows with 40-word overlap (`rag/chunking.py`), PDF page markers kept, short lines repeated 3+ times dropped. **Not section-aware**: headings and line breaks are not preserved.
- `rag/index.py` writes `index/<index_id>/` atomically; the ID hashes chunk content, dates, category and model, so an unchanged corpus reuses the directory. `index/current.json` selects it; `AGRIINTEL_INDEX_ID` overrides.

### 2.3 Retrieval
1. Eligibility before ranking: publication date <= `knowledge_as_of`. An undated document is eligible only from its retrieval date (`undated="strict"`, default).
2. A company named in the question limits retrieval to its documents (`entity_filter`, alias table in `rag/search.py`).
3. BM25 (k1 1.5, b 0.75, statistics from eligible chunks only) and exact cosine over normalised BGE vectors, top 50 each.
4. Reciprocal rank fusion (constant 60), at most 3 chunks per document, top 5.

### 2.4 Alternatives considered
| Choice | Alternatives | Why this one | Honest caveat |
|---|---|---|---|
| Exact NumPy cosine | FAISS, a vector database | 2,065 chunks; exact and instant; FAISS is not in the lock file | README section 13 allows either |
| Hybrid RRF | BM25 only, vector only, weighted scores, smaller fusion constant, larger pool, document-first | Kept because the README requires hybrid and it is at least equal on the original set | BM25 beats it on the held-out set |
| Filter before ranking | Filter after | Late documents can't affect ranks or IDF | |
| 250-word windows | Section-aware chunking | Simple and uniform across HTML and PDF | Section-aware chunking was not tried; README asks for it |
| Deterministic router | Model-based routing | Free, fast, testable | Keyword rules will misroute; routing accuracy is unmeasured |
| Deterministic validator | Model judge | Cannot be talked round, costs nothing | Checks numbers and IDs, not meaning |
| Abstention by the answering model | Score threshold | Answerable and unanswerable scores overlap | Unmeasured at scale |
| One shared MCP process over stdio | Process per question, HTTP transport | Start-up was 3 to 6 s per question | One process; reconnect race suspected (R-19) |

## 3. Retrieval evaluation and failed experiments
Index `idx_1360bcb78f03`, strict policy, after the entity filter. Full detail: `docs/rag/RETRIEVAL_EVALUATION.md`.

| Set | Method | Recall@5 | MRR |
|---|---|---:|---:|
| Original 32 (25 answerable) | BM25 / vector / hybrid | 0.80 / 0.84 / 0.84 | 0.760 / 0.616 / 0.760 |
| Held-out 23 (15 answerable) | BM25 / vector / hybrid | **0.80** / 0.533 / 0.733 | 0.597 / 0.380 / 0.546 |

Both sets were written by the implementer. Median search about 13 ms; no late document returned.

| Experiment | Result |
|---|---|
| Session-1 claim "hybrid wins" (21 documents: 0.88 vs BM25 0.80) | Dropped to 0.84 with 6 more filings; held-out 0.533 vs BM25 0.667 |
| Pool 200, fusion constant 10, weighted 0.7/0.3, document-first | No useful gain |
| Entity filter and cap 3 | Held-out hybrid 0.533 -> 0.733; designed after seeing the failures, so unconfirmed |
| Score threshold for abstention | Ranges overlap (answerable 0.684 to 0.880, not 0.575 to 0.785); rejected |
| Reranker, period-aware filter | **Not tried** |

## 4. MCP tools
| README section 14 tool | State |
|---|---|
| `search_knowledge`, `get_sales_metrics`, `get_dealer_performance`, `get_inventory_health`, `predict_dealer_risk`, `explain_prediction`, `evaluate_action` | Registered |
| `rank_risks` (added by contract C4/C5) | Registered |
| `forecast_demand`, `compare_dealers`, `find_trade_candidates`, `simulate_scenario` | **Missing**. Services on an unapproved branch |
| `query_metrics`, `find_growth_opportunities`, `get_action_outcomes` (ADR 0004) | **Missing** |

So: 8 registered; 7 of the original 11 present, 4 missing; 3 ADR tools missing.

## 5. LangGraph state, routing and agents
- **State** (`agents/state.py`): question, scope, intent, route, tool results, evidence, subjects, charts, decisions, passages, answer, citations, mode, attempt, failures, trace. No request ID; nothing is persisted.
- **Routes:** `knowledge` (context -> answer), `data` (query -> answer), `investigation` (query -> context -> recommend if an action is asked -> answer), `abstain` (not chosen by the router: it results from empty tool results, no passages, or the model saying the evidence does not answer).
- **Query & Analytics agent:** inventory, predictive (`rank_risks`, or `predict_dealer_risk` + `explain_prediction`) or observed performance.
- **Context & Research agent:** one `search_knowledge` call; for investigations it prefixes fixed market terms to the question (not built from the findings).
- **Commercial Recommendation agent:** `evaluate_action` for ACT-03 and ACT-10 on the **first subject only**; picks by feasibility then ID. No cost or impact comparison.
- "Agent" here means a graph node with a defined tool set. Only the answer node calls a language model.

## 6. Language model, latency, tokens, cost
| Item | Measured |
|---|---|
| Working model | `gemini-3.1-flash-lite`, by setting `GEMINI_MODEL`. **The code default is still `gemini-3.8-flash`**, which failed every call (503/504): without the variable, answers fall back |
| Availability (one probe, 2026-12-15) | 4 of 20 listed models callable |
| 16-task benchmark | 3.1-flash-lite and 3.5-flash-lite each 16/16 correct, grounded, schema-valid; tokens 38,441 in and about 1,260 out; about $0.0115 and $0.0147 (provider prices retrieved 2026-12-15) |
| Workflow, 21 runs, 3.1-flash-lite | 0 failed, all `llm` mode; warm median 4.4 s, max 17.0 s; model call over 99% of the time; 24 generations (3 regenerated after validation) |
| Workflow without a model | Warm median 30 ms; server start 4.2 s once |
| Not measured | Tokens and cost per investigation, p95 end to end, memory, cache effect, single-agent comparison, 3.8 against Flash-Lite |

The 16 tasks are retrieval-answer tasks built from the implementer's own questions, keeping only those whose answer was retrieved: they compare models, they do not measure the system.

## 7. Verification of answers and abstention
- `agents/validator.py`: at least one citation; every citation is a retrieved chunk, a computed evidence ID or the playbook decision; every number traces to cited text, cited values (percent and K/M/B scaling), the question or the playbook reasons. **Dates and years are not checked.** A number can pass by matching an unrelated figure in a cited passage.
- Up to 2 regenerations, then a labelled `deterministic_fallback` report.
- **Defect:** `InvestigationResult.validation` is always `passed=True`, including after a failed validation. The failure appears only in the answer text and the trace.
- Abstention: seen working on one live question (Deere revenue) and in tests; never measured across categories.

## 8. Shared-service dependencies
| Needs | From | State |
|---|---|---|
| `services.metrics` (six functions used) | ML workstream | Merged and working. Import it before `services.predictions` (circular import) |
| Demand, comparison, trade, scenario, opportunity services; metric registry | ML workstream | Unmerged, gate not approved |
| New contract types (`availability`, `freshness`, scenario evidence, request types) | Lead | On `main` and integration branches; **not adopted** here. Compatibility of this branch with them is untested |
| Outcome read for `get_action_outcomes` | Product workstream | `services/ops_store.py` on `feat/product-engineering`; unmerged |
| Consumer of `investigate()` | Product workstream | `ui/copilot.py` calls it with a 90 s timeout and does not use `on_progress`. Worst case here is longer (45 s timeout x 2 attempts x 3 generations) |

## 9. Requirement by requirement
Status words: **Implemented** (tested by implementer only), **Partial**, **Missing**. All are **not independently verified**.

### R-01 Curated public corpus with metadata (README 8.2, 13)
- **Original:** about 15 to 25 documents with URL, publisher, dates, checksum, status; official sources only.
- **Actual:** 27 documents with manifest rows. **Evidence:** `data/manifests/public_documents.csv`, `pipelines/public_data/`.
- **Tests:** `tests/test_public_data.py`, 6 pass. **Status:** Implemented.
- **Limitations:** 8 undated; headings and sections not preserved; NASS, FRED key and one paywalled source gaps stand. Refreshing is manual.
- **Dependencies:** API keys if release dates are recovered. **Next:** release dates and vintages (A2-DQ3).

### R-02 Parsing and chunking
- **Original:** section-aware chunking, stable chunk IDs, pages or sections preserved.
- **Actual:** fixed word windows with page markers; IDs `<doc_id>#<seq>`. **Evidence:** `rag/chunking.py`.
- **Tests:** `tests/rag/test_chunking.py`. **Status:** Partial.
- **Limitations:** not section-aware; chunk IDs change if chunking changes. **Dependencies:** none. **Next:** test section-aware chunking against independent questions.

### R-03 Embeddings and vector search
- **Original:** BGE-small, exact or FAISS. **Actual:** as specified, exact NumPy. **Evidence:** `rag/index.py`, index meta.
- **Tests:** real-corpus tests; vector Recall@5 0.84 and 0.533. **Status:** Implemented.
- **Limitations:** weak on quarter-specific figures. **Dependencies:** local model cache. **Next:** none until retrieval is re-evaluated.

### R-04 Keyword and hybrid retrieval
- **Original:** BM25 and reciprocal rank fusion; compare three methods, assume no winner.
- **Actual:** as specified, plus entity filter and cap 3. **Evidence:** `rag/search.py`, section 3.
- **Tests:** `tests/rag/test_search.py`, `test_real_corpus.py`. **Status:** Implemented.
- **Limitations:** no advantage over BM25 shown; alias table is hand-written and covers three companies. The module docstring still says undated documents stay retrievable (stale: strict is the default).
- **Dependencies:** independent questions. **Next:** confirm the filter on questions someone else wrote; then try a reranker.

### R-05 Date and source filters, historical safety (13; G-13; C6)
- **Original:** apply as-of and source-type constraints in retrieval and check the final set.
- **Actual:** filters before ranking; strict undated rule; category filter. **Evidence:** `rag/search.py`.
- **Tests:** yes; 201 late hits under the old policy, 0 under strict. **Status:** Implemented.
- **Limitations:** 8 product pages are unavailable at 2026-10-31; no separate final-set assertion at answer time. Contract C6 still describes the old rule.
- **Dependencies:** lead amends C6. **Next:** owner decision D-2.

### R-06 Retrieval evaluation (21.1)
- **Original:** independently reviewed labels; Recall@K, MRR, citation support, groundedness, latency.
- **Actual:** Recall@5, MRR, latency on implementer-written sets. **Evidence:** `evaluation/retrieval_eval.py`, `results/`.
- **Results:** section 3. **Status:** Partial.
- **Limitations:** not independent; no citation-support or groundedness study. **Dependencies:** a second author. **Next:** independent labels.

### R-07 Source classes and synthetic-policy labelling
- **Original:** every invented policy visibly labelled at retrieval and in citations.
- **Actual:** label on the playbook and in recommendation rationale; no policy documents exist. **Evidence:** `config/playbook.json`.
- **Tests:** playbook tests. **Status:** Partial.
- **Limitations:** passages carry no explicit source-class field (all are public today). **Dependencies:** none. **Next:** add the field before any synthetic document is indexed.

### R-08 Treat retrieved text as untrusted
- **Original:** evidence, never instructions; test misleading retrieved instructions.
- **Actual:** stated in the system prompt and tool description; tools are read-only, so an injected instruction has no write to call. **Evidence:** `agents/llm.py`.
- **Tests:** none for injection. **Status:** Partial. **Limitations:** untested. **Dependencies:** none. **Next:** injection cases in the benchmark.

### R-09 Competitive intelligence (4, 13; G-12)
- **Original:** comparable AGCO, Deere, CNH disclosures; compare periods and segments and disclose non-comparability.
- **Actual:** Deere and CNH 10-K and two 10-Qs each, retrievable. **Evidence:** manifest, index.
- **Tests:** retrieval only. **Status:** Partial.
- **Limitations:** no comparability check or disclosure; periods don't align (Deere's fiscal quarters; no Q1 for Deere or CNH; CNH Q3 filed after the snapshot); CMP-02 not tested.
- **Dependencies:** none. **Next:** run the competitive questions from the matrix.

### R-10 Market and geographic signals (4, A-08)
- **Original:** dated public evidence and county or territory demand proxies.
- **Actual:** national reports as passages only. **Status:** Partial (market), Missing (geographic).
- **Evidence:** corpus. **Tests:** none specific. **Limitations:** market series unused; no regional data (A2-DQ4).
- **Dependencies:** ML services; public regional data. **Next:** A2-DQ3 then DQ4.

### R-11 Genuine MCP server and client (14)
- **Original:** real FastMCP server; agents use a protocol client.
- **Actual:** stdio server, shared connection, reconnect, build pinning, no API keys passed to the server. **Evidence:** `mcp_server/`.
- **Tests:** 29 tests; MCP results equal direct service results. Median overhead about 1.6 ms (session-1 measurement).
- **Status:** Implemented. **Limitations:** no per-call timeout on the client; `k` and `limit` are not capped by the server (the README asks for limits, timeouts and caps); see R-19.
- **Dependencies:** none. **Next:** add caps and a timeout.

### R-12 The full tool set (14; ADR 0004)
- Section 4. **Status:** Partial (8 registered; 4 original and 3 ADR tools missing).
- **Evidence:** `server.py`, pinned tool list test. **Tests:** pass for registered tools only.
- **Limitations:** 21 matrix questions have no tool. **Dependencies:** ML services approved and merged; product outcome read. **Next:** wrap services when approved.

### R-13 External MCP client interoperability (14, P1)
- **Original:** same server, an independent client, same values and evidence.
- **Actual:** none. **Evidence/tests:** none. **Status:** Missing.
- **Limitations:** only my own client has been used. **Dependencies:** none. **Next:** MCP Inspector against the same snapshot.

### R-14 Three-agent workflow and routes (12)
- **Original:** three agents, conditional routing, knowledge-only and data-only skip unneeded nodes.
- **Actual:** section 5. **Evidence:** `agents/workflow.py`.
- **Tests:** `tests/agents`, 19 pass, all four outcomes. 21 live runs, 0 failed.
- **Status:** Implemented. **Limitations:** keyword router; routing and tool-selection accuracy unmeasured; no comparison of matched dealers, no conflicting-source flagging, query not built from findings.
- **Dependencies:** `compare_dealers`. **Next:** measure routing on independent questions.

### R-15 Typed state and traceability (12)
- **Original:** Pydantic state with request ID; record tool, arguments, duration, result or error, evidence, route, validation; persist saved investigations.
- **Actual:** TypedDict state, trace events with arguments, duration and error. **Evidence:** `state.py`, `InvestigationResult.trace`.
- **Tests:** yes. **Status:** Partial.
- **Limitations:** no request ID, no persistence, state is not Pydantic, returned evidence is not tied to each trace event.
- **Dependencies:** product store. **Next:** agree persistence with the product workstream.

### R-16 Evidence classes and provenance (12; G-16)
- **Original:** distinguish observation, prediction, attribution, public context, hypothesis, synthetic policy.
- **Actual:** observation, prediction, attribution and public context used and labelled in prompts and fallback. **Evidence:** `EvidenceRecord`.
- **Tests:** yes. **Status:** Partial.
- **Limitations:** public passages use `data_build_id="index:<id>"` as a stopgap; no hypothesis or scenario evidence; G-16 states not adopted.
- **Dependencies:** lead's typed provenance ruling. **Next:** decision D-3, then A2-DQ5.

### R-17 Numeric and citation validation; bounded retries
- **Original:** every material number traces to evidence; validate IDs, dates, types, chart correspondence, playbook constraints; at most two retries; fail closed.
- **Actual:** section 7. **Evidence:** `validator.py`.
- **Tests:** yes. **Status:** Partial.
- **Limitations:** dates, source types and charts unchecked; no support or entailment check; `validation.passed` defect.
- **Dependencies:** none. **Next:** fix the result flag first.

### R-18 Abstention and safety
- **Original:** abstain on missing data, private policy, false premise, unauthorized writes; 90% target.
- **Actual:** abstain paths above; no write tools exist. **Evidence:** workflow, tool list.
- **Tests:** a few cases; rate unmeasured. **Status:** Partial.
- **Limitations:** no explicit refusal for write or invalid-metric requests; the router sends unmatched questions to `knowledge`. **Dependencies:** benchmarks. **Next:** run the 16 status-D questions.

### R-19 Reliability of tool calls
- **Original:** failed tools recover or fail visibly (21.2, 21.3).
- **Actual:** restart once on transport failure; tool errors raised. **Evidence:** `client.py`, `test_lifecycle.py`.
- **Results:** **`test_concurrent_investigations_from_threads` failed once** in this review's full run (`MCPError: Connection closed`) and passed 3 of 3 times when its file ran alone. **Status:** Partial.
- **Limitations:** cause not established. Suspected: `call_tool` drops and restarts the shared connection without checking whether another caller already did. This matters for a multi-user Streamlit app.
- **Dependencies:** none. **Next:** reproduce under load, then fix. **This is the first code task when work resumes.**

### R-20 Playbook ACT-01 to ACT-10 (16)
- **Original:** versioned catalog with prerequisites, owners, outcomes; verified/conditional/infeasible; compare alternatives.
- **Actual:** ACT-03 and ACT-10; forecast trigger at risk >= 0.5 with positive projected shortfall (my assumption). **Evidence:** `config/playbook.json`, `agents/playbook.py`.
- **Tests:** feasibility tests pass. **Status:** Partial (2 of 10).
- **Limitations:** no impact value or alternative comparison; thresholds are assumptions; top subject only.
- **Dependencies:** trade, opportunity and scenario services. **Next:** ACT-01 once trade candidates are approved.

### R-21 Live model with labelled fallback (23)
- **Actual:** streaming, structured output, bounded retries, fallback; token use traced. **Evidence:** `agents/llm.py`.
- **Results:** section 6. **Status:** Implemented. **Limitations:** unavailable default model; provider quotas; no token streaming to a UI.
- **Dependencies:** key and quota. **Next:** decision D-1.

### R-22 Charts (15, my part)
- **Original:** agents select validated chart specifications from real results.
- **Actual:** two bar `ChartSpec`s. **Status:** Partial. **Evidence:** `workflow.py`. **Tests:** indirect only.
- **Limitations:** no line charts; correspondence not checked; rendering belongs to the product workstream. **Dependencies:** product chart engine. **Next:** agree the specs needed.

### R-23 Latency, tokens, cost, cache (9.3, 21.3)
- **Actual:** section 6. **Status:** Partial. **Evidence:** `results/`. **Tests:** n/a.
- **Limitations:** small samples, one machine; no per-investigation cost; no cache. **Dependencies:** shared cache (ML). **Next:** record tokens in `workflow_perf`.

### R-24 50-question Copilot benchmark (21.2)
- **Actual:** not run. **Evidence:** question file exists unmerged, without expected answers. **Status:** Missing.
- **Tests:** none. **Limitations:** scoring needs independently computed answers. **Dependencies:** merge, expected values from the lead. **Next:** obtain ground truth before the first run, and do not tune on it.

### R-25 136-question answerability (A-14, A2-DQ7)
- **Actual:** not run. **Evidence:** matrix on `main`. **Status:** Missing. **Tests:** none.
- **Limitations:** depends on v2 data and missing tools. **Dependencies:** A2-DQ6; lead's SQL. **Next:** run the status-D and status-A questions for registered tools first.

### R-26 Single-agent comparison and optional judge (21.4)
- **Actual:** none. **Status:** Missing. **Evidence/tests:** none. **Dependencies:** R-24. **Limitations:** the three-agent benefit is unproven. **Next:** after the benchmark.

### R-27 Follow-up tasks on `main`
| Task | State |
|---|---|
| A2-DQ1 undated documents | Done on this branch (strict); unavailable-competitor abstention seen once, not tested |
| A2-DQ2 Deere and CNH | Partial: filings not quarterly releases; periods not matched; CMP-02 untested |
| A2-DQ3 release dates and vintages | Not started |
| A2-DQ4 regional observations | Not started |
| A2-DQ5 G-16 states and scenario evidence | Not started |
| A2-DQ6 ADR 0004 tools | Not started |
| A2-DQ7 136-question benchmark | Not started |

## 10. Decisions for the project owner
| # | Decision | My recommendation |
|---|---|---|
| D-1 | Default model: keep `gemini-3.8-flash` or change to `gemini-3.1-flash-lite`? | Change the default; you already chose it as the working model |
| D-2 | Accept strict undated handling (8 product pages unavailable at 2026-10-31) and amend C6? | Accept |
| D-3 | Typed provenance: who defines public, warehouse, model and scenario source fields? | The lead, before new tools are added |
| D-4 | Who writes independent retrieval questions and benchmark answers? | Someone other than this workstream |
| D-5 | Merge this branch before or after the v2 data and ML gate? | Review it now; merge after re-running on v2 |

## 11. Folder tree
```
rag/
  corpus.py        manifest -> Document (publication and retrieval dates)
  chunking.py      word windows with page markers
  index.py         BGE embedder; build and publish index/<id>/
  search.py        eligibility, entity filter, BM25 + vector, fusion, per-document cap
  build.py         python -m rag.build
mcp_server/
  server.py        8 tools over stdio
  client.py        Connection, ToolSession, ToolService
agents/
  router.py        keyword intent and dealer/territory IDs
  state.py         LangGraph state
  workflow.py      graph, three agents, fallback report; investigate()
  llm.py           Gemini streaming, schema, retries
  validator.py     number and citation checks
  playbook.py      ACT-03 and ACT-10 feasibility
config/playbook.json        synthetic sample policy
pipelines/public_data/      document and market-data acquisition
data/manifests/             what was fetched, when, checksums
evaluation/
  retrieval_questions.json, heldout_questions.json   implementer-written sets
  retrieval_eval.py, retrieval_strategies.py         retrieval results
  llm_benchmark.py, model_probe.py, llm_prices.json  model comparison
  llm_latency.py, mcp_latency.py, workflow_perf.py   timings
  results/                                           raw result files
tests/rag (31), tests/mcp_server (29), tests/agents (19), tests/test_public_data.py (6)
docs/rag/          design, corpus, retrieval evaluation, latency
docs/handover/     this file
```

## 12. Fresh-context handover
**You are** the RAG, MCP and LangGraph workstream. Implementation is **paused** until the lead verifies the predictive service checkpoint.

**Read first:** `CLAUDE.md`, this file, `docs/project/plans/2026-12-13_parallel-launch.md` on `origin/main` (A2-DQ tasks), ADR 0004, `docs/data/DATA_QUESTION_COVERAGE.md`.

**Rules:** edit only the owner paths in section 0; never merge into or push to `main`; run the `agriintel-gate` skill before commits; never print secrets; don't tune against the 50 or 136 questions; no stand-in tools.

**Run:**
```bash
export AGRIINTEL_DATA_ROOT=~/Projects/AgriIntel-AI/data GEMINI_MODEL=gemini-3.1-flash-lite
.venv/bin/python -m pytest tests -q          # about 3.5 minutes
.venv/bin/python -m evaluation.retrieval_eval
.venv/bin/python -m evaluation.workflow_perf --no-llm
```
Tests publish their index into the shared data root (`index/current.json`).

**When work resumes, in order:**
1. Fix R-19 (reconnect race) and the `validation.passed` flag (R-17).
2. Merge the approved `main` (with the lead's agreement); re-run everything on the approved v2 snapshot.
3. Wrap the approved services (four tools), then the three ADR 0004 tools.
4. External MCP client check.
5. Benchmarks with independent ground truth.
