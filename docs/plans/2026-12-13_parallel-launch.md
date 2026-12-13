# Parallel launch plan: first vertical slice
Status: **proposed in P0.1 (2026-12-13), awaiting approval.** Deadline: demonstration-ready on 2026-12-17.

**Question the slice answers:** Which dealerships are likely to miss their sales targets, why, and what should management do?

## Ownership
| Session | Worktree and branch | Owns (only these paths) |
|---|---|---|
| Agent 1: Data and ML (Sonnet) | `AgriIntel-Data`, `feat/data-engineering` | `config/generation/`, `config/models.json`, `pipelines/synthetic/`, `pipelines/gold/`, `database/`, `services/metrics.py`, `services/cache.py`, `models/`, `validation/`, `docs/ml/`, matching tests |
| Agent 2: Agentic AI (Sonnet) | `AgriIntel-RAG`, `feat/agentic-rag` | `pipelines/public_data/`, `data/manifests/`, `rag/`, `mcp_server/`, `agents/`, `config/playbook.json`, `evaluation/`, `docs/rag/`, matching tests |
| Agent 3: Product (Sonnet) | **New:** `AgriIntel-Product`, `feat/product-engineering` | `app.py`, `ui/`, `services/ops_store.py`, `automation/`, `.streamlit/`, `tests/e2e/`, matching tests |
| Integration lead (Opus, on demand) | `AgriIntel-AI`, `main` | `contracts/`, requirements files, Makefile, specs, README reconciliation, PROGRESS, CHANGELOG, merges |

- **Why a new Product worktree:** no dashboard, UI, action store or Slack code exists on any branch. Putting it in the ML or RAG worktree would mix two owners in one branch. It should branch from `main` after the three merges.
- **Why ML moves into the Data worktree:** one session can't work in two checkouts at once, and the models need the new snapshot straight away.
- **`AgriIntel-ML` and `feat/ml-validation` are kept, not deleted.** After the merge, the lead uses that checkout to run the validator and leakage checks independently of Agent 1.
- **Numbering changed:** "Agent 1/2/3" in `docs/ml/` and `docs/rag/` mean the old data, ML and RAG streams.

## Before launch (integration lead, needs approval)
1. Push and merge, in the order under "Push and pull request sequence".
2. Settle rulings C0.1 to C0.5 in `docs/INTERFACE_CONTRACTS.md`.
3. Write `contracts/models.py` (C3) with tests.
4. Commit the dependency manifests, install `libomp`, and pass the install check in `docs/DEPENDENCIES.md`.
5. Create the Product worktree, merge `main` into the two reused branches, and build each `.venv` from the lock file.
6. Set `AGRIINTEL_DATA_ROOT` to the main checkout's `data/` folder and copy in the existing public data and dev build (ignored files don't travel through Git).

## Minimum implementation for the slice
| Link | Minimum | Deferred, still in scope |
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
- Read `CLAUDE.md`, `docs/INTERFACE_CONTRACTS.md` and this file first.
- The design is approved: implement test-first, without a new design or brainstorming phase, and don't spawn other agents.
- Edit only the paths you own. If a contract must change, stop and ask the integration lead.
- Check current library docs with Context7 before using DuckDB, FastMCP, LangGraph, Streamlit or XGBoost APIs.
- Never hardcode metrics, invent results or print secrets. Label synthetic data.
- Commit locally after each numbered task. Don't push or merge.
- Finish with a session report in `docs/sessions/` listing real commands and results.

### Agent 1: Data and ML
1. **Make the dataset pass the independent validator.** Apply C0.1 in `validation/` (with a negative test proving that `new` units still may not have pre-history shipments). Apply C0.2 to C0.5 in the generator. *Done when* both suites pass and `python -m validation.run` on the dev build exits 0.
2. **Publish the first snapshot.** Build `warehouse.duckdb` and `active.json` (C2) from dev, then generate the interview profile once and repeat. *Done when* both builds pass validation, with row counts, bytes, runtime and peak memory recorded. Never pad rows to hit planning counts.
3. **Metric service.** `get_sales_metrics`, `get_dealer_performance`, `get_inventory_health` (C4). *Done when* results match independently written SQL fixtures, and zero or missing targets return null. **Tell the lead at this point: Agents 2 and 3 are waiting for it.**
4. **Risk and forecast models.** Point-in-time dealer-month features; use the splits in `validation/leakage.py`. Logistic vs XGBoost for risk; seasonal naive vs XGBoost for dealer revenue. *Done when* truncation-invariance checks pass and test metrics with row counts and both baselines are saved. Keep the simpler model if XGBoost doesn't win.
5. **Explain and rank.** `predict_dealer_risk`, `explain_prediction`, `rank_risks`. *Done when* SHAP values add up to the model margin within 1e-4, and shortfall equals max(target − forecast, 0).

### Agent 2: Agentic AI
1. **Retrieval.** Chunk the 21 cached documents; build BM25, BGE vectors and rank fusion, with filters applied before ranking (C6). *Done when* tests prove that documents dated after `knowledge_as_of` are never returned and undated ones are flagged.
2. **Retrieval evaluation.** At least 25 hand-written questions, including unanswerable ones. *Done when* Recall@5 and MRR are reported for BM25, vector and hybrid, whichever wins.
3. **MCP server and client** over stdio (C5), starting with `search_knowledge`, then the metric tools once Agent 1 finishes task 3. *Done when* a test starts the server as a separate process, lists the tools and calls each one.
4. **Playbook and `evaluate_action`** for ACT-03 and ACT-10 (C10). *Done when* missing prerequisites return `conditional` or `infeasible`, never `verified`.
5. **LangGraph workflow** (C7): router, three agents, validator, at most 2 retries. *Done when* tests cover the data-only, knowledge-only, full investigation and abstain routes; every number in an answer traces to an `evidence_id`; and the run without an API key is labelled `deterministic_fallback`.

### Agent 3: Product
1. **Chart engine** (C8): actual/target/forecast line and ranked bar. *Done when* tests compare plotted values with the source `ToolResult`, and bad columns, mixed builds and empty data are handled explicitly.
2. **Decision store** (C9). *Done when* tests cover duplicate request IDs, illegal transitions and persistence after restart.
3. **App shell and Command Center:** three workspaces, shared filters, as-of date, prototype disclosure, KPI row, trend and top-three priorities. Until Agent 1 publishes, show a "no snapshot published" state, not sample numbers. *Done when* KPIs match direct service calls and the dashboard works with no LLM key.
4. **Copilot workspace:** call `investigate()`; show the answer, chart, citations, `mode` and a collapsed trace. Selecting a dealer carries its scope and prediction ID across.
5. **Review screen and end-to-end test:** recommendation to saved decision. *Done when* a browser test completes dashboard → dealer → investigation → chart → decision, and the decision survives an app restart.

## Launch prompts
Start each session in its worktree and paste one line.

**Agent 1** (in `~/Projects/AgriIntel-Data`):
> You are Agent 1, Data and ML, for AgriIntel AI. Read CLAUDE.md, docs/INTERFACE_CONTRACTS.md and docs/plans/2026-12-13_parallel-launch.md, then complete the Agent 1 brief, tasks 1 to 5, in order. Follow the rules for all agents. After task 3, report that the metric service is ready, then continue. Stop after task 5.

**Agent 2** (in `~/Projects/AgriIntel-RAG`):
> You are Agent 2, Agentic AI, for AgriIntel AI. Read CLAUDE.md, docs/INTERFACE_CONTRACTS.md and docs/plans/2026-12-13_parallel-launch.md, then complete the Agent 2 brief, tasks 1 to 5, in order. Follow the rules for all agents. If the metric service isn't merged when you reach its tools in task 3, do task 4 first. Stop after task 5.

**Agent 3** (in `~/Projects/AgriIntel-Product`):
> You are Agent 3, Product Engineering, for AgriIntel AI. Read CLAUDE.md, docs/INTERFACE_CONTRACTS.md and docs/plans/2026-12-13_parallel-launch.md, then complete the Agent 3 brief, tasks 1 to 5, in order. Follow the rules for all agents. If snapshots or investigate() aren't available yet, build against the contract's empty states and never against invented numbers. Stop after task 5.

## Push and pull request sequence
**Not executed; needs approval.** It avoids pushing straight to `main`. Use merge commits: squash or rebase merges would replace the recorded checkpoint commits.

```bash
# 1. Documentation and configuration from local main
git push origin main:refs/heads/docs/p0.1-audit
gh pr create --base main --head docs/p0.1-audit --title "P0.1: v2.0 specification, audit and shared configuration"
gh pr merge docs/p0.1-audit --merge        # only after review
git fetch origin && git merge --ff-only origin/main

# 2. Back up the three feature branches
git push -u origin feat/data-engineering feat/ml-validation feat/agentic-rag

# 3. One pull request per branch, in this order
gh pr create --base main --head feat/ml-validation      # no conflict
gh pr create --base main --head feat/data-engineering   # no conflict
gh pr create --base main --head feat/agentic-rag        # requirements.txt conflict once Data is merged
```
A dry run with `git merge-tree` found one conflict in total: `requirements.txt` between Data and RAG. Resolve it on `feat/agentic-rag` using the agreed manifest, not either side.

## Schedule
| Date | Target | Cut first if late |
|---|---|---|
| Sun 13 Dec | Merges, contracts, environment; snapshot and metric service; retrieval; chart engine and decision store | Interview-scale build |
| Mon 14 Dec | Models, MCP, LangGraph, Copilot: **vertical slice working (P0.4)** | XGBoost tuning |
| Tue 15 Dec | Full dashboard, wider playbook, outcomes (P0.5, P0.6) | Extra chart types, ACT-04 to ACT-09 |
| Wed 16 Dec | One-shot monitoring run and briefing (P0.7), evaluation (P0.8); **feature freeze in the evening** | Scheduler, Slack, single-agent comparison |
| Thu 17 Dec | Rehearsal, fixes, demonstration | None |
