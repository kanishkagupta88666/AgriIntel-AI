# AgriIntel AI: final engineering handover

Closed 19 December 2026. This document is the starting point for anyone running, maintaining or resuming the project. It supersedes the status statements in earlier handovers and session reports, which are kept as history.

**State in one paragraph.** AgriIntel AI is a working public demonstration on Azure. It uses synthetic commercial data, provisional forecasts and simulated decisions. The data and models were independently reviewed and accepted with limits. The RAG and agent layer was independently reviewed once, put on hold, and then corrected. Those corrections are developer-tested and have not been independently retested.

Evidence labels used below:

| Label | Meaning |
|---|---|
| **Independent** | Checked by a reviewer separate from the implementer, with recorded evidence |
| **Developer-tested** | Checked by the implementer, or by the integration lead who also changed the code |
| **Unverified** | Not checked, or checked too narrowly to support a claim |

## Contents

1. [Project overview](#1-project-overview)
2. [Architecture](#2-architecture)
3. [Data engineering](#3-data-engineering)
4. [Machine learning](#4-machine-learning)
5. [RAG and agentic AI](#5-rag-and-agentic-ai)
6. [Product functionality](#6-product-functionality)
7. [Deployment and operations](#7-deployment-and-operations)
8. [Reproducibility](#8-reproducibility)
9. [Artifact inventory](#9-artifact-inventory)
10. [Final verification](#10-final-verification)
11. [Future improvements](#11-future-improvements)

## 1. Project overview

**Business problem.** A regional sales total can hide a struggling dealer. In the demo data the network reached 108.5% of its August–October 2026 retail target while dealer D0015 reached 69.6%. Finding that dealer, understanding the position and agreeing a follow-up normally takes several reports and tools.

**Objective.** Let a manager go from a sales discrepancy to evidence, a forecast, feasible options and a recorded human decision in one place.

| Intended user | Workflow |
|---|---|
| Regional or district sales manager | Find dealers behind target, investigate why they are flagged, choose a follow-up |
| Sales finance | Resolve finance prerequisites on a proposal before a manager decides |
| Commercial leadership | Read the morning briefing, compare territories, review outcomes |

**Delivered.** Command Center dashboard, chart-aware Copilot, dealer investigation with three agents, recommendation review, Decision and Impact Center, weekday Slack briefing, and a public Azure deployment.

- Live application: <https://agriintel.calmsky-2767d913.northcentralus.azurecontainerapps.io> (no sign-in; the first visit can take about a minute while the service starts)
- Source: <https://github.com/kanishkagupta88666/AgriIntel-AI> (public). Keep secrets, datasets and model files out of Git and GitHub Releases

The project is independent and has no affiliation with AGCO.

## 2. Architecture

```mermaid
flowchart TD
    subgraph Offline[Offline build, prepared Mac]
        Gen[Seeded synthetic generator] --> Bronze[26 Parquet tables]
        Bronze --> Gate[Independent validator and reconciliation]
        Gate --> Gold[DuckDB warehouse]
        Gold --> Train[Training, calibration, SHAP]
        Train --> Marts[Model package and 10 marts]
        Public[27 public documents] --> Index[BM25 and BGE index]
    end
    Gold & Marts & Index --> Bundle[Checksummed private bundle]
    Bundle --> Blob[Private Azure Blob Storage]
    subgraph Azure[Azure Container Apps, 0 to 1 replica]
        UI[React and Plotly] <--> API[Python HTTP adapter]
        API --> Reader[Isolated analytical reader]
        API --> Graph[LangGraph: query, context, recommendation]
        Graph <--> MCP[15 MCP tools over stdio]
        MCP --> Reader
        Graph --> Gemini[Gemini, optional]
        Graph --> Checks[Evidence and feasibility checks]
        API --> Ledger[SQLite decision ledger]
        Sched[Weekday scheduler] --> Slack[Slack briefing]
    end
    Blob --> Reader
    Ledger <--> Blob
```

**Data flow to a decision.** Configuration and seed → Parquet tables → validation gate → DuckDB warehouse → features, models and marts → scoped services → dashboard and MCP tools → agent investigation → evidence checks → human review → simulated outcome.

| Component | Role | Code |
|---|---|---|
| Python analytics | Metrics, predictions, opportunities, scenarios | `src/services/`, `src/models/`, `src/pipelines/` |
| React frontend and HTTP adapter | Dashboard, Copilot, decisions, limits | `src/frontend/` |
| DuckDB and Parquet | Read-only warehouse and marts; one Parquet file per table | `src/pipelines/gold/`, `src/database/` |
| LangGraph agents | Routing, three roles, validation, bounded retries | `src/agents/` |
| MCP server | 15 tools in a separate process | `src/mcp_server/` |
| Retrieval | Hybrid search over public documents | `src/rag/` |
| Docker and Azure | Linux amd64 image, Bicep templates, hosted wrapper | `deploy/integrated/` |

Gemini selects facts and wording. Code supplies every figure, checks every line and can answer without a model. More detail: [architecture](../architecture/ARCHITECTURE.md), [interfaces](../architecture/INTERFACE_CONTRACTS.md), [decision records](../architecture/adr/).

## 3. Data engineering

### Generation

A seeded NumPy simulator (generator 2.0) creates the commercial history from [configuration](../../config/generation/interview.json). It simulates events in order: demand, shipments, stock, CRM activity, sales, ownership, service and parts. Stock snapshots are derived from movements, not sampled. The same seed gives identical tables (26 of 26 hashes matched across two builds).

| Assumption | Value |
|---|---|
| Period | 1 January 2022 to 31 October 2026; targets planned through January 2027 |
| Scale | 5 territories, 120 dealers, 15,000 customers, 158 products |
| Macro path | Scripted: 2022 boom, 2023–2024 downturn, recovery |
| Targets | Planned each October from prior sales, with no view of the macro path |
| CRM | 30% win probability; about 69% of next-quarter sales are already open opportunities |
| Scenario elasticities | Price −1.2; finance rate −0.05 per point. Assumed, never measured |

None of these values is a cited industry benchmark. The target-miss rate falls from 68.4% in training to 44.5% in test because of the scripted macro path. It was documented, not tuned away.

### Dataset

| Seed | Build | Rows | Parquet | Use |
|---|---|---:|---:|---|
| 42 | `syn-interview-s42-v2.0-3a0ed2a85d` | 3,214,774 | 23.9 MB | Served by the application |
| 7 | `syn-interview-s7-v2.0-61868c870f` | 3,227,556 | 23.9 MB | Robustness |
| 2026 | `syn-interview-s2026-v2.0-dffae65623` | 3,219,584 | 23.9 MB | Robustness |

Seed 42 has 26 tables. Largest and most used:

| Table | Rows | Table | Rows |
|---|---:|---|---:|
| `crm_activity` | 763,302 | `inventory_movement` | 92,843 |
| `crm_stage_event` | 517,395 | `equipment_unit` | 88,753 |
| `inventory_snapshot` | 446,260 | `wholesale_shipment` | 45,340 |
| `crm_close_estimate` | 350,508 | `retail_sale` | 43,909 |
| `parts_transaction` | 325,752 | `sales_target` | 42,822 |
| `crm_opportunity` | 156,567 | `dealer_order` | 42,546 |
| `service_record` | 131,623 | `financing_offer` | 37,362 |

Grains, keys and columns: [data dictionary](../data/DATA_DICTIONARY.md) and [schema v2](../data/DATA_SCHEMA_V2.md). The ten marts range from 2,023 rows (`mart_demand_history`) to 160,915 (`mart_inventory_health`).

Storage is one Parquet file per table with no physical partitions. At 24 MB, partitioning would only add small files. [Partitions and lineage](../data/DATA_PARTITIONS_AND_LINEAGE.md) keeps logical layers, storage, schema and ML splits separate.

### Quality controls

- **Validation (Independent).** 312 checks passed, 0 failed and 2 optional public-data checks were skipped, for each of the three seeds. `src/validation/` imports nothing from the generator.
- **Reconciliation (Independent).** Units, stock ledger, snapshots, ownership and the wholesale split reconcile on all three seeds. Pre-2022 opening receipts are excluded from period wholesale revenue.
- **Leakage (Independent on the approved build).** No rows after the origin, nested truncation holds, no event-history violations, and every target was planned before its origin. `crm_opportunity.product_id` is the eventual product, so features must use `quoted_product_id`.

### Versions and lineage

Configuration hash → generator version → table SHA-256 → validation report → warehouse `build_info` → model card → evidence ID in an answer.

Two snapshots exist on purpose. The application uses the sealed v2 build above. The shared pointer `data/gold/active.json` still names the earlier `syn-interview-s42-v1a.2-00e438b8bd` (1,717,914 rows), which the regression tests use. Do not change that pointer without the owner's approval.

## 4. Machine learning

All results are on synthetic data. The 2026 test window had been inspected before the final review, so it is not a fresh holdout.

### Served models

| Model ID | Purpose | Method |
|---|---|---|
| `risk-logistic-3a0ed2a85d-016b4891` | Chance a dealer misses target over the next 3 complete months | Logistic regression, C = 1.0, Platt calibration, threshold 0.4779 |
| `forecast-xgboost-3a0ed2a85d-b93e9b6e` | Dealer retail revenue, next 3 months | XGBoost, absolute-error objective |
| `demand-xgboost-3a0ed2a85d-527b99d8` | Units by territory and product family, 1–3 months | XGBoost, Poisson objective |
| `opportunity-bundle-3a0ed2a85d-35f6b5a47207-review` | Review lists: replacement, parts, CRM conversion, win-back | Random forest, histogram gradient boosting, random forest, XGBoost |
| `applicability-envelope-3a0ed2a85d-896e547f72f0` | Decides when a prediction is shown, warned about or withheld | Training envelopes with validation cutoffs |

Package `s42-v2-a3ef88e10f7e`, marts `marts-3a0ed2a85d-3dbd6594`. Rule-based methods cover projected shortfall, allocation review, voluntary trades, price and financing scenarios, and PTx compatibility.

### Results

| Task | Test rows | Result | Baseline |
|---|---:|---|---|
| Dealer risk | 960 | Average precision 0.735, ROC AUC 0.770, Brier 0.196, precision 0.625, recall 0.749 | Prevalence 0.445; attainment rule 0.562 |
| Dealer revenue | 960 | WAPE 22.28%, MAE $1.03M, bias −$287K, 80% interval covers 78.75% | Seasonal naive WAPE 33.2% |
| Territory-family demand | 945 | WAPE 17.04%, MAE 3.50 units, 80% interval covers 75.03% | Seasonal naive WAPE 22.2% |
| CRM conversion | 32,436 | Average precision 0.420 | Prevalence 0.138 |
| Parts purchase | 37,673 | Average precision 0.802 | Prevalence 0.515 |
| Replacement | 70,401 | Average precision 0.421; 0.106 for customers with no same-family quote | Prevalence 0.091; 0.038 |
| Win-back | 3,223 | Average precision 0.527 | Review only |

The risk, revenue and demand model rows are from the [independent review](../ml/ML_READINESS_INDEPENDENT.md). Attainment-rule, seasonal-naive and CRM and parts prevalence figures come from the implementer's [evaluation](../ml/ML_METHODOLOGY.md).

### How models were chosen

- **Splits by outcome window:** training 2022–2024, validation 2025, test January–October 2026. Windows that cross a boundary are purged. For dealer risk: 2,280 training, 1,200 validation, 960 test, 480 purged, 240 immature and 120 inference rows.
- **Features:** sales history, attainment, planned targets, pipeline, close estimates, activity, financing, supply, margin, stock age and aftermarket. Each has a visibility rule in [features](../ml/FEATURES.md).
- **Preprocessing:** median imputation with missing indicators, scaling and one-hot encoding. Fitted on training data only.
- **Selection:** classification takes the simplest candidate not significantly worse than the best on validation average precision. Forecasting takes the lowest validation WAPE.

| Task | Chosen | Alternatives evaluated |
|---|---|---|
| Dealer risk | Logistic (validation AP 0.829) | XGBoost 0.769, majority, prevalence and two rules |
| Revenue | XGBoost | Random forest (tied), seasonal naive, exponential smoothing |
| Demand | XGBoost | Histogram boosting, Tweedie objective, seasonal naive, trailing mean |
| Dealer-by-family demand | Rejected | Best validation WAPE 0.777; 47% of months are zero |
| PTx propensity | Rejected | Average precision 0.0084. Only compatibility is shown |

SARIMA, LightGBM and survival models were not run. [Model selection](../ml/MODEL_SELECTION_REPORT.md) records why.

**Explainability.** SHAP values explain the revenue model, and exact linear contributions explain risk. Contributions reproduce the risk margin to about 1e−14. They describe the model, not the cause of a dealer's position.

### Limits that must stay in place

- Risk probabilities run high. Use them for review, not as literal odds.
- Both 80% intervals cover less than 80% of outcomes.
- Of 120 current dealer-risk rows, 107 show drift and 13 are materially outside training conditions. Those probabilities are still shown, with a warning. Opportunity lists do hide scores for materially unusual rows.
- Projected shortfall is target minus forecast. It is not recoverable revenue.
- Win-back likelihood is withheld for 444 of 1,843 customers; they get a historical-spend review instead.
- Anomaly detection is monitor-only (precision 0.11 to 0.22, recall 7 of 9 injected events).

## 5. RAG and agentic AI

### Corpus and index

27 public documents: AGCO filings and earnings releases, Deere and CNH filings, USDA reports, the Purdue/CME barometer, and Fendt, Massey Ferguson and Precision Planting product pages. Sources, dates, licences and SHA-256 values are in the [manifest](../../data/manifests/public_documents.csv). Copyrighted text is not redistributed.

**Deployed configuration:** index `idx_43f1ae99b483`, section-aware chunks capped at 480 tokens with no overlap (3,411 passages), BGE-small embeddings (384 dimensions), BM25 plus dense search joined by reciprocal rank fusion, a company filter, and a limit of 3 passages per document. Undated documents are usable only from the day they were retrieved.

### Retrieval comparisons

Developer-tested, on 40 answerable questions written by the implementer and reused during design:

| Chunking | Method | Recall@5, set 1 / set 2 | Median ms |
|---|---|---|---:|
| Section | **Hybrid with company filter (adopted)** | 0.84 / 0.867 | 9 |
| Section | BM25 | 0.76 / 0.667 | 3 |
| Section | Dense | 0.80 / 0.600 | 7 |
| Section | Hybrid plus cross-encoder reranker | 0.72 / 0.800 | 431 |
| Window | Hybrid | 0.84 / 0.733 | 9 |
| Window | BM25 | 0.80 / 0.800 | 3 |

- **Chunking:** 15 variants. Without a cap, about 310,000 tokens were never embedded. The 480-token cap found 33 of 40 answers against 34 uncapped, which is within noise.
- **Reranking:** rejected. It was slower and no better.
- **Independent retrieval check** (18 questions, earlier indexes): window hybrid found 18 of 18 and section hybrid 16 of 18. The sample is too small to call a winner. The deployed 480-token index has not been scored on a new blind set.

### Answer evaluation

| Evaluation | Result | Status |
|---|---|---|
| Public-document answers with `gemini-3.1-flash-lite` | 16 of 16 correct and grounded | Developer-tested; small, and excludes 3 retrieval misses |
| Cited passage contains the answer | 28 of 32 | Developer-tested; pattern match, not human judgement |
| Frozen 50-question benchmark | 0 of 50 fully correct | **Independent**, before remediation and without a model. Not rerun |
| 136-question coverage matrix | Not executed | Unverified |

The 0 of 50 result describes revision `71cc7ad`, not the deployed release. It stays the only independent end-to-end score, so quote no general accuracy figure for the Copilot.

### Agents

| Agent | Responsibility |
|---|---|
| Query | Chooses tools, gathers typed evidence, builds charts |
| Context | Finds dated public passages, drops passages that contain instructions |
| Recommendation | Assesses playbook actions and asks the other agents for missing evidence once |

The router handles simple questions with scoped calculations, document questions with the context agent, and "why" or "what should we do" questions with all three. Agents share one typed state holding scope, results, evidence, passages, decisions and trace. Validation can send an answer back twice. Runs have time and token budgets and can be cancelled.

**MCP tools (15).** `get_sales_metrics`, `get_dealer_performance`, `get_inventory_health`, `predict_dealer_risk`, `explain_prediction`, `rank_risks`, `search_knowledge`, `evaluate_action`, `forecast_demand`, `compare_dealers`, `simulate_scenario`, `find_trade_candidates`, `find_growth_opportunities`, `query_metrics`, `get_action_outcomes`.

**Playbook.** [Ten actions](../../config/playbook.json), from a dealer transfer (ACT-01) to a target review (ACT-10). Only the performance discussion (ACT-03) and monitoring (ACT-10) can be verified outright. The rest stay conditional until named consents or data exist. Nothing is executed.

### Safeguards

- Figures, units, entities, periods and citations are checked against tool results before an answer is shown.
- Passages that contain instructions are removed. Text in a question, document or model response carries no approval authority.
- The assistant refuses approvals, execution, SQL or file access, causal proof, dates after the cutoff and unsupported terms. It answers `NOT ANSWERED` when evidence fails.
- Outbound content to Gemini is limited to the question, synthetic results and public passages.

### Known limits

- Keyword routing can miss unfamiliar phrasing. Validation is not semantic entailment and can reject a fair paraphrase.
- Table rows, columns and page spans in extracted documents were not checked for fidelity. Verify financial figures at the source.
- Conflicts between documents are not detected.
- The safety corrections await an independent retest. See [remediation status](../rag/P04_REMEDIATION_STATUS.md) and the [independent findings](https://github.com/kanishkagupta88666/AgriIntel-AI/blob/8cffb7267fe32663a60edc8bd82df6da0194f4a1/docs/P04_VERIFICATION.md).

## 6. Product functionality

| Feature | What it does |
|---|---|
| Command Center | Sales against target, dealer priorities, regional performance, outlook, stock age and pipeline, with period, territory, dealer and product filters |
| Chart-aware Copilot | Answers questions about a selected chart in the current filters. The server owns chart values; the browser sends only a reference |
| Dealer investigation | Observed performance, forecast, contributions, evidence, options and limits for one dealer |
| Conversation history | Separate chats with New Chat and switching. Held for the browser session |
| Activity panel | Real stages, elapsed time and cancellation. Details show provenance and validation |
| Recommendation review | Sends a proposal with its evidence. Feasibility is checked again at approval |
| Decision and Impact Center | Simulated approval, rejection, deferral, assignment, completion, outcome and closure |
| Human approval | Visitors use a temporary practice ledger. Owner records need a manager or finance key |
| Briefing and monitoring | Weekday Slack briefing, notifications with duplicate protection. Individual Slack alerts are off |

Outcomes are typed in by a reviewer and cannot show that an action caused a change. Screenshots: [final](../screenshots/final/). Walkthrough video: [demo](../screenshots/demo/walkthrough.mp4) (sample interface).

The older Streamlit workspace (`src/app.py`) is kept for regression tests and is not deployed.

## 7. Deployment and operations

### Current deployment

Checked 19 December 2026, read-only.

| Item | Value |
|---|---|
| Subscription, group, region | Azure for Students, `agriintel-demo`, North Central US |
| App and revision | Container app `agriintel`, revision `agriintel--0000007`, healthy, 100% of traffic |
| Image | `agriintel/integrated:6cc8cf8-amd64-r5` at `sha256:0554a993a2727f7ecc5e30145933523f835cba0173c0a22b031751bda9f59faa` |
| Source | Product and agents `6cc8cf8`; analytical runtime `5972952` |
| Private bundle | SHA-256 `34bbf9ef9061439af1dbb33692516c848fca0ff930e6397e07a7d152b5e275a0` |
| Size | 2 vCPU, 4 GiB, 0–1 replicas |
| Rollback | Revision `agriintel--0000006` (r4.1) and earlier ones are retained, inactive |

**The live image predates the `src/` reorganization.** It keeps the old flat layout inside the container. Main contains the same application in the new layout. A future build will use the new layout; that build has not been made or deployed.

**Identities and storage.** Two managed identities: one can only pull the image, the other can read the `artifacts` container and write the `ledger` container. Storage has no public blobs and no account keys, TLS 1.2 or later and 7-day soft delete. The temporary upload roles have been removed. Find resource names with `az resource list -g agriintel-demo -o table`.

### Configuration and secrets

| Secret (stored in Container Apps) | Purpose |
|---|---|
| `viewer`, `manager`, `finance` | Access keys for review mode and owner decisions |
| `gemini` | Gemini API key for a free-tier project |
| `slack` | Incoming webhook for the briefing |

Owner copies are in `~/.config/agriintel/` with owner-only permissions. Never print, commit or paste them.

| Setting | Live value |
|---|---|
| `AGRI_PUBLIC_ACCESS` | 1: no sign-in, privileged actions still need a key |
| `AGRI_DAILY_ASKS` | 400 questions a day |
| `AGRI_DAILY_LLM_CALLS` | 250 Gemini calls a day |
| `AGRI_SLACK_BRIEFING` | 1: weekday briefing on |
| `AGRI_SLACK_ALERTS` | Empty: no individual alerts |
| `AGRIINTEL_MODEL_ALLOWLIST` | `gemini-3.1-flash-lite`, `gemini-3.6-flash`, `gemini-3.8-flash` |

### Limits and spending

- **Usage limits:** 8 questions a minute and 60 an hour per session, plus the daily caps, which survive restarts. When the Gemini cap or its storage is unavailable, answers fall back to calculations.
- **Spending:** recorded cost for 1–19 December is **USD 0.00001**, all storage. Billing can lag by a day or more.
- **Protection:** at most one replica, scale to zero, and the student subscription's credit limit. Azure disables the subscription when credit runs out unless someone selects pay-as-you-go. Do not select it. **No Azure budget alert is configured.**
- **Free allowance:** about 25 active hours a month at this size. The briefing uses roughly 11.

### Slack briefing

Scheduled for 08:00 Central on weekdays. An Azure schedule wakes the app at 07:55 and releases it after 08:15. **The first scheduled briefing was delivered on Friday 18 December 2026 at 14:00:47 UTC (HTTP 200 from Slack).** Next: Monday 21 December, 08:00 CST. A failed send is recorded and not retried.

Check delivery in the app's notification area. `briefing_status` in the dashboard response has the same record.

### Routine operations

Use the Azure CLI signed in to the student subscription. Commands that change Azure are marked.

```sh
curl -s -o /dev/null -w '%{http_code}\n' https://agriintel.calmsky-2767d913.northcentralus.azurecontainerapps.io/healthz
az containerapp revision list -g agriintel-demo -n agriintel --all -o table
az containerapp logs show -g agriintel-demo -n agriintel --tail 100 --format text

# CHANGES AZURE: restart the current revision
az containerapp revision restart -g agriintel-demo -n agriintel --revision agriintel--0000007
```

**Rollback.** Redeploy the earlier image through the normal deployment script. It is the route every release has used, and it creates a new revision.

```sh
# CHANGES AZURE: deploy r4.1 again. Run from a clean checkout signed in to the student subscription.
AGRI_RELEASE=5aa419f-41c4a0d-5972952-amd64-r4.1 \
AGRI_IMAGE_DIGEST=sha256:847bd3e989c27804631f9f33a916a363ab5396963526232c728940e1792a944f \
AGRI_ARTIFACT_SHA=34bbf9ef9061439af1dbb33692516c848fca0ff930e6397e07a7d152b5e275a0 \
GEMINI_FREE_CONFIRMED=yes SLACK_BRIEFING=1 deploy/integrated/azure/deploy.sh app
```

To restore r5, use the same command with its release, `6cc8cf8-amd64-r5`, and the digest above. Afterwards check `/healthz`, the revision's traffic and the dashboard. A rollback has not been rehearsed on the live app. The startup script on main supports both container layouts but has only been checked offline since the reorganization.

| Symptom | Likely cause | Action |
|---|---|---|
| First page takes about a minute | Cold start from zero replicas | Wait. Check `/healthz` |
| "Data snapshot changed" | Page is older than the running build | Reload |
| HTTP 429 | Session or daily limit | Wait for the time in `Retry-After` |
| Answers say no model was used | Gemini quota, limit or outage | Expected fallback. Check the key's free-tier quota |
| App will not start | Ledger or bundle could not be read | Read the logs. Check the app identity's storage roles |
| No briefing | Failed send, or the app did not wake | Check the notification area and the `daily-window` rule |

### Pausing or removing

When idle the app already scales to zero, so there is normally nothing to stop. To stop it completely:

```sh
# CHANGES AZURE: stop all replicas, keep everything
az containerapp revision deactivate -g agriintel-demo -n agriintel --revision agriintel--0000007
# Resume
az containerapp revision activate -g agriintel-demo -n agriintel --revision agriintel--0000007
```

Deactivating also stops the Slack briefing. These two commands are documented by Microsoft but have not been tried on this app. If activation is refused, redeploy r5 as described above.

Deleting the resource group removes everything, including the decision history, after the soft-delete window. It also removes the only confirmed copy of the r5 image, so save that first. Full runbook: [deploy/integrated](../../deploy/integrated/README.md).

## 8. Reproducibility

### Interface sample: public source only

No private files or credentials. Needs uv, Node.js 22.12 or later and, on a Mac, `brew install libomp`.

```sh
git clone https://github.com/kanishkagupta88666/AgriIntel-AI.git && cd AgriIntel-AI
uv venv --python 3.11
uv pip install --python .venv/bin/python --require-hashes -r requirements.lock
npm --prefix src/frontend ci && npm --prefix src/frontend run build
PYTHONPATH=src .venv/bin/python -m frontend.server --sample
```

Open <http://127.0.0.1:3000>.

### Full application on another machine

**First copy these from the original Mac** (about 100 MB; see the [inventory](#9-artifact-inventory)):

1. Model package `s42-v2-a3ef88e10f7e`
2. Dataset package `syn-interview-s42-v2.0-3a0ed2a85d`
3. Index folder `idx_43f1ae99b483`
4. The BGE model cache, or download `BAAI/bge-small-en-v1.5` at revision `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a`

The Azure bundle alone is not enough. It holds only runtime files, and the local launcher verifies the full model package.

Then, with the copies in `~/agri-private/`:

```sh
mkdir -p ~/Projects && cd ~/Projects
git clone https://github.com/kanishkagupta88666/AgriIntel-AI.git AgriIntel-Demo
git clone https://github.com/kanishkagupta88666/AgriIntel-AI.git AgriIntel-Approved-Runtime
git -C AgriIntel-Approved-Runtime checkout --detach 5972952

# Environments at the paths the launcher expects
uv venv --python 3.11 AgriIntel-RAG/.venv
uv pip install --python AgriIntel-RAG/.venv/bin/python --require-hashes -r AgriIntel-Demo/requirements.lock
uv venv --python 3.11 AgriIntel-Approved-Runtime/.venv
uv pip install --python AgriIntel-Approved-Runtime/.venv/bin/python --require-hashes -r AgriIntel-Approved-Runtime/requirements.lock

# Verify the copies, then place them
(cd ~/agri-private/s42-v2-a3ef88e10f7e && shasum -a 256 -c SHA256SUMS --quiet)
(cd ~/agri-private/syn-interview-s42-v2.0-3a0ed2a85d && shasum -a 256 -c SHA256SUMS --quiet)
mkdir -p AgriIntel-Approved-Runtime/data/models
cp -R ~/agri-private/s42-v2-a3ef88e10f7e AgriIntel-Approved-Runtime/data/models/

cd AgriIntel-Demo
ROOT=../AgriIntel-RAG/logs/p04-v2-root
PYTHONPATH=src ../AgriIntel-RAG/.venv/bin/python -m mcp_server.v2_root ../AgriIntel-Approved-Runtime \
  ~/agri-private/syn-interview-s42-v2.0-3a0ed2a85d/warehouse.duckdb "$ROOT"
mkdir -p "$ROOT/index" && cp -R ~/agri-private/idx_43f1ae99b483 "$ROOT/index/"
printf '{"index_id": "idx_43f1ae99b483"}\n' > "$ROOT/index/current.json"

scripts/demo prepare
scripts/demo start      # http://127.0.0.1:3000
scripts/demo stop       # from another terminal
```

The warehouse is linked, so keep `~/agri-private` in place. Local runs are deterministic and send nothing to Gemini or Slack.

This path was rehearsed on 19 December from fresh clones in an empty folder, on the same Mac. The app was healthy in 4 seconds, completed a D0015 investigation and refused an approval request. The rehearsal **reused existing Python environments and the BGE cache**, so installing them on a different machine is untested.

### Rebuild rather than restore

- **Data:** `PYTHONPATH=src .venv/bin/python -m pipelines.synthetic.generate --help`, then `python -m validation.run` on the output. Use the recorded seed and configuration.
- **Public corpus:** `PYTHONPATH=src .venv/bin/python -m pipelines.public_data.fetch_documents`, then `python -m rag.build`. Pages may have changed, which would change the index.
- **Models:** retraining creates new model IDs, which the approved runtime rejects until they are reviewed.

### Tests

```sh
.venv/bin/python -m pytest tests src deploy --ignore=tests/e2e -q   # unit, contract, service, agent and UI
.venv/bin/python -m pytest tests/e2e -q                             # needs Playwright and Chromium
.venv/bin/python -m pytest deploy/integrated -q                     # hosting only
```

Without private data, warehouse- and index-dependent tests fail or skip. With it, set `AGRIINTEL_V2_RUNTIME`, `AGRIINTEL_V2_ROOT`, `AGRIINTEL_TEST_RUNTIME` and `AGRIINTEL_TEST_PREVIEW`, and place the v1a.2 `gold`, `models` and `index` folders under `data/`. Browser tests overwrite screenshots, so use a disposable clone.

### Build and deploy

Needs Docker Desktop, the restored environment and the owner's approval for Azure changes.

```sh
tag="agriintel/integrated:$(git rev-parse --short HEAD)-amd64"
deploy/integrated/build.sh "$tag"
sha=$(.venv/bin/python -c 'import json; print(json.load(open("logs/amd/build/code/bundle.json"))["sha256"])')
deploy/integrated/check.sh "$tag" "logs/amd/$sha.tar"
deploy/integrated/check_hosted.sh "$tag" "logs/amd/$sha.tar"
```

To deploy, set `AGRI_RELEASE`, `AGRI_IMAGE_DIGEST` and `AGRI_ARTIFACT_SHA` explicitly, because the script defaults point at an old release. Follow [Deploy a newer image](../../deploy/integrated/README.md#deploy-a-newer-image).

## 9. Artifact inventory

Every checksum marked ✓ was recomputed on 19 December 2026 and matched. Paths are relative to `~/Projects` on the original Mac.

| Artifact | Version | Location | SHA-256 |
|---|---|---|---|
| Dataset, seed 42 ✓ | `…s42-v2.0-3a0ed2a85d`, 44 files | **Mac**: `AgriIntel-AI/data/candidates/schema-v2/` | List `d5fa6dffd19d70335208e9459bf91407cdfc688fc3b629c473e6024d67dc258f` |
| Warehouse, seed 42 ✓ | 49.6 MB | **Mac** (in the package above) and **Azure** (in the bundle) | `0f4da32705bb35c4add152f02862ed2e6a1e6b807c90da98bd5531b7480029c5` |
| Dataset, seed 7 ✓ | `…s7-v2.0-61868c870f`, 44 files | **Mac**: same folder | List `e736be0cdc94d42fe6cdcff5cbb4eed6ffd0f397c1c86cf8ffdf6e9f670156cb` |
| Dataset, seed 2026 ✓ | `…s2026-v2.0-dffae65623`, 44 files | **Mac**: same folder | List `8737b3c21123c003bd01742bb074524e7e8b98f09a22da2bfd26074e27b6849f` |
| Model package, policy and marts ✓ | `s42-v2-a3ef88e10f7e`, 58 files, 34 MB | **Mac**: `AgriIntel-Data/data/models/`; runtime files also in **Azure** | List `a3ef88e10f7e4d128d5054c1cc70c9a00acc0a3015e8127c7646a292e57cafd1` |
| Analytical marts | `marts-3a0ed2a85d-3dbd6594` | In the package and bundle | `a3973e053ba357b57840b3c0f8d5c9d46b7551b02141890d4c2179123186f2ff` |
| Retrieval index | `idx_43f1ae99b483` | **Mac**: `AgriIntel-Final-Demo/logs/demo/index/`; **Azure** | Chunks `5bcf22901d6fa097eeb974cfd85a6f7c3f1dcacdb932c10798793a5784ecacd0`; embeddings `d2742f1b55ca51df78da23d6d9c163a5e6467fb6a93f950abd4087ae4a0f9663` |
| Public documents and market data | 27 documents, 2,794 observations | **Mac**: `AgriIntel-RAG/data/` (about 88 MB) | Per file in [manifests](../../data/manifests/) |
| Private runtime bundle ✓ | 222 MB | **Mac**: `AgriIntel-Final-Demo/logs/amd/`; **Azure** `artifacts` container | `34bbf9ef9061439af1dbb33692516c848fca0ff930e6397e07a7d152b5e275a0` |
| Docker image, live | `6cc8cf8-amd64-r5` | **Azure** registry. No saved archive on the Mac | `0554a993a2727f7ecc5e30145933523f835cba0173c0a22b031751bda9f59faa` |
| Docker images, earlier | r1 to r4.1 and a first r5 build | **Azure** registry. An early r3 archive is on the Mac | In the registry |
| Decision ledger and usage counters | Live state | **Azure** `ledger` container only | Changes daily |
| Earlier shared snapshot ✓ | v1a.2 pointer | **Mac**: `AgriIntel-AI/data/gold/` | Pointer `5711ec09e4b11a2e99609080839b351f664625f99de871838a299a4d47650da2` |
| Operational backup ✓ | 16 December, 185 files | **Mac**: `AgriIntel-AI/data/ops/shutdown-20261216/` | List `45ac5d1afcd4cebf9ff9b9d2d3b7dfb229e41e8103aa04daa4af2e652c238249` |
| Independent verification set ✓ | 592 files | **Mac**: `~/Library/Application Support/AgriIntel/PrivateVerification/20261216/`. Keep apart from development | List `064d69aef180ea022190960230d977c39841d91fd490b3c11e80ff1e6fe63140` |
| Profiling and ML reports (HTML) | v1a.4, v2 | **Mac**: `AgriIntel-AI/data/reports/` | v2 data profile `479debd8f35eddb4de60ee013e3e80c378f1097335662f5a8bcf326bd7f312d6`; ML v2 `66d61d4f610e516c3afb1cafb2e7515e35eb89d6e2308f40f19969f634ae7d1b` |
| Evaluation results | Data, ML, scenarios, RAG, agents | **GitHub**: `artifacts/`, `src/evaluation/results/` | Git |
| Screenshots and walkthrough | Final and earlier | **GitHub**: `docs/screenshots/` | Git |
| Azure configuration | Bicep, scripts, runbook | **GitHub**: `deploy/integrated/` | Git |
| Session checkpoints | All sessions | **GitHub**: `docs/sessions/`; private notes on the **Mac** in `AgriIntel-Final-Demo/logs/final/` | Git |
| Secrets | Gemini, Slack, role keys | **Mac**: `~/.config/agriintel/`; **Azure** app secrets | Never record |

### Still only on the Mac

The Mac has no Time Machine destination configured. These have no confirmed copy elsewhere:

1. The complete model package. Azure has the runtime files but not the evidence.
2. The Parquet tables for all three seeds, and the seed 7 and 2026 warehouses. These can be regenerated from the seed and configuration.
3. The public document corpus. It can be downloaded again, though pages may change.
4. The independent verification set and the operational backup.
5. Owner copies of the secrets. They can be rotated.

Copy items 1 to 4 to an encrypted external drive. The r5 image has the opposite risk: the only confirmed copy is in Azure.

## 10. Final verification

### Closure checks, 19 December 2026

Run on main at `bcc0f9d` (the `src/` layout) with the approved data, in a disposable clone.

| Check | Result |
|---|---|
| Agents, MCP and retrieval | 184 passed |
| Contracts, data, ML and services | 218 passed, 2 skipped |
| Independent validation suite | 143 passed |
| UI, frontend and deployment | 267 passed, 13 skipped, 1 failed |
| Browser end-to-end | 13 passed |
| **Total** | **825 passed, 15 skipped, 1 failed** |
| Restore rehearsal | Passed, with the limits in section 8 |
| Hosted application | Health, page and dashboard returned 200 on the expected build |
| Slack | First scheduled delivery confirmed |
| Credentials | No match in the full pushed history. No data, model or key files tracked |

**The failure.** `test_v2_preview.py::test_v2_chromium` is an opt-in test that clicks "View data health". That control was removed when the dashboard was redesigned (`1a217c9`). The test is out of date; the application is not affected.

**The skips.** 13 need a running local or trial server, or an opt-in flag. 2 need a separate model preview.

### Hosted verification, 18 December 2026

[Release record](../sessions/2026-12-18_codex_integrate-final-demo_release.md): D0015 and D0088 investigations with Gemini, follow-ups, cancellation, session isolation, and a simulated decision from submission to closure. Warm investigations took 3 to 6 seconds in single runs, so no percentile is claimed. No live Gemini question was asked during closure.

### What was verified by whom

| Area | Independent | Developer-tested only | Unverified |
|---|---|---|---|
| Data | Validation, reconciliation, leakage and determinism | Realism choices | Resemblance to real dealers |
| Models | Scores, calibration, replay, package integrity | Robustness seeds, ablations | Performance on real outcomes |
| Retrieval | Earlier indexes on 18 questions | Deployed index and chunking | Table and page fidelity |
| Agents | Earlier revision, put on hold | All corrections and the deployed release | 50- and 136-question runs, human-reviewed answers |
| Product and hosting | None | Browser, container and hosted checks | Load, accessibility audit, penetration test |

### Dependencies

`npm audit` found 0 vulnerabilities in production frontend packages. Python packages are mutually compatible, but `pip-audit` reports known advisories in three pinned packages:

| Package | Exposure | Fix |
|---|---|---|
| `pypdf` 5.9.0 (many) | Used only when downloading public documents. The server never parses PDFs | 6.21.4 or later |
| `setuptools` 81.0.0 (2) | Present in the hosted image; not called by the application | 84.1.0 |
| `torch` 2.11.0 (1) | Loads one pinned local embedding model | 2.13.0 |

They were left unchanged because an upgrade needs a rebuilt image and a new retrieval check. Fix them before the next deployment.

## 11. Future improvements

In suggested order:

1. **Independent RAG and agent benchmark.** Retest the safety corrections, score the deployed index on a new blind set, and run the 50 and 136 questions.
2. **Answer quality.** Collect human-reviewed answers first, then measure whether an LLM judge agrees with them. The judge code exists in `src/evaluation/judge.py`, but no reviewed labels exist.
3. **Dependency updates**, with the next image build from the `src/` layout.
4. **Forecast reliability.** Correct the bias, widen the intervals until they reach 80% coverage, and review the drift that affects most dealers.
5. **Real data.** Connect approved dealer data, confirm the definitions and targets with sales teams, and revalidate every model.
6. **Production controls.** Company sign-in and roles, separation of manager and finance duties, central logs, an Azure budget alert, load tests and a penetration test.
7. **Latency and retrieval.** Shorten the cold start, improve routing for unfamiliar phrasing, and check table extraction.

### Resuming work

Read this document, then [PROGRESS](../project/PROGRESS.md), [requirement status](../architecture/TRACEABILITY.md) and [CLAUDE.md](../../CLAUDE.md). Branch from `main`. Older feature branches are history: `main` contains their useful work, and their `.gitignore` predates the current layout. Two hold material that was deliberately left unmerged: `integrate/p04-independent-verification` (independent evaluation evidence) and `integrate/interview-app` (an untested prototype that the final demo replaced).
