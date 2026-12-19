# AgriIntel AI

## 1. Project overview

AgriIntel AI helps agricultural equipment sales teams investigate which dealers are likely to miss target, examine the evidence and decide what to review next. A dashboard, a conversational assistant and a decision log share the same commercial data.

This independent demonstration uses **synthetic commercial records, provisional forecasts and simulated actions**. Public documents provide separate market context. The project has no affiliation with AGCO.

**Maintaining or resuming the project?** Start with the [final engineering handover](docs/handover/FINAL_PROJECT_HANDOVER.md).

## 2. Business problem and objectives

A regional sales total can hide a struggling dealer. For example, the demo network reached 108.5% of its August–October 2026 retail target while dealer D0015 reached 69.6%. The application helps a manager move from that discrepancy to a forecast, inspect stock and open quotes, and record a follow-up with an owner.

## 3. Live application

**[Open AgriIntel AI on Azure](https://agriintel.calmsky-2767d913.northcentralus.azurecontainerapps.io)** · No sign-in required. The first visit can take longer while the service starts.

Try asking **“Why is D0015 highlighted for priority review?”** Then ask **“What action should management consider?”** Expand the evidence before sending a recommendation for simulated review.

## 4. Main product features

- **Command Center** compares retail sales with targets, ranks dealer risks and shows inventory age, pipeline and opportunities. Filter by period, territory, dealer or product family.
- **AI Copilot** answers questions about a selected chart, supports follow-ups and keeps separate conversations. The collapsible Activity panel shows live stages, elapsed time and cancellation status. Expand Details to inspect provenance and validation.
- **Decision and Impact Center** records simulated approvals, rejections and deferrals. Assign an owner, record a follow-up measurement and inspect the history.
- **Morning briefing** posts a summary to Slack at 08:00 Central time on weekdays. The first scheduled delivery succeeded on 18 December 2026.

## 5. System architecture

```mermaid
flowchart LR
    UI[React dashboard and chat] <--> API[Python application]
    API --> Analytics[Scoped analytics]
    API --> Graph[LangGraph investigation]
    Graph <--> Tools[MCP tools]
    Tools --> Analytics
    Analytics --> Data[DuckDB and model outputs]
    Tools --> Docs[Public document index]
    Graph <--> Model[Gemini when available]
    API --> Review[Human review and SQLite ledger]
```

The [architecture guide](docs/architecture/ARCHITECTURE.md) explains the deployment, data boundaries and evidence checks.

## 6. Data engineering and synthetic dataset

The [verified seed-42 build](docs/sessions/2026-12-16_integration-lead_integrate-verified-handover_final-data-readiness-gate-v2.md) contains **3,214,774 rows across 26 tables**. Five US territories and 120 synthetic dealers have sales, targets, inventory movements and customer activity through October 31, 2026. Future targets are plans.

The pipeline validates event histories and reconciles inventory before publishing a versioned DuckDB warehouse. Ten analytical tables serve the snapshot. [Data contracts](docs/data/DATA_SCHEMA_V2.md) distinguish measured fields from assumptions.

## 7. Machine learning and explainability

A calibrated logistic model estimates the chance of missing target over the next three complete months. XGBoost forecasts dealer revenue and territory-level product demand. SHAP explains how features influence predictions. These associations cannot establish causation.

Projected shortfall is the positive gap between target and forecast. It measures exposure. An intervention may recover none of it.

## 8. RAG, MCP and multi-agent LangGraph workflow

Simple questions can use scoped dashboard calculations directly. Complex investigations route among three roles for quantitative analysis, document research and recommendations. They access 15 tools through the Model Context Protocol (MCP).

Retrieval-augmented generation (RAG) combines keyword search and local embeddings over 27 public documents. Source dates and citations accompany relevant passages. A playbook defines ten possible actions. Evidence checks and a fresh feasibility check govern approval. The assistant can withhold an answer when evidence is insufficient.

## 9. Technology stack

| Layer | Tools |
| --- | --- |
| Interface | React, TypeScript, Vite, Plotly |
| Services and storage | Python 3.11, Pydantic, DuckDB, Parquet, SQLite |
| Models and retrieval | scikit-learn, XGBoost, SHAP, BGE, BM25 |
| Orchestration and hosting | LangGraph, FastMCP, Gemini, Docker, Azure Container Apps |

## 10. Application screenshots

![Command Center with synthetic retail sales, dealer priorities and charts](docs/screenshots/final/synthetic-v2-dashboard.png)

[Live investigation](docs/screenshots/final/synthetic-v2-activity.png) · [Copilot](docs/screenshots/final/synthetic-v2-copilot.png) · [Decision history](docs/screenshots/final/synthetic-v2-decisions.png) · [Mobile dashboard](docs/screenshots/final/synthetic-v2-mobile.png)

The activity capture shows the hosted demo. The other screenshots show the earlier integrated preview.

## 11. Installation and local execution

For the **interface sample** on Apple Silicon, install uv, Node.js 22.12+ and OpenMP (`brew install libomp`). From the repository root, use a fresh Python environment.

```sh
uv venv --python 3.11
uv pip install --python .venv/bin/python --require-hashes -r requirements.lock
npm --prefix src/frontend ci
npm --prefix src/frontend run build
PYTHONPATH=src .venv/bin/python -m frontend.server --sample
```

Open [localhost:3000](http://127.0.0.1:3000/). The sample uses test fixtures and a scripted Copilot response. No credentials are needed.

Python code lives under `src/` with unchanged package names, so run module commands from the repository root with `PYTHONPATH=src`. Tests need no setting: the root `conftest.py` adds it (`.venv/bin/python -m pytest tests src`).

The **full application** requires the reviewed analytical runtime, private warehouse, model package, search index and cached embeddings. On a prepared Mac, run `scripts/demo prepare` and `scripts/demo start`. See [how to restore it on another machine](docs/handover/FINAL_PROJECT_HANDOVER.md#8-reproducibility). Use the hosted application to explore the full workflow without local artifacts.

## 12. Docker and Azure deployment

The [integrated build](deploy/integrated/build.sh) creates a Linux amd64 image. A separate private bundle supplies data and models. Azure pulls the image from a private registry and accesses Blob Storage through managed identities. The app scales from zero to one replica and runs independently of a developer computer.

See the [container checks](deploy/integrated/README.md) and [Azure configuration](deploy/integrated/azure/app.bicep).

The hosted revision runs the r5 image built before the `src/` reorganization. That image keeps the earlier flat layout inside the container; the source layout change does not alter it. A future build from this layout exports the same packages under `/opt/product/src` and `/opt/agent/src`. The approved analytical runtime is a separate pinned checkout and is unaffected.

## 13. Testing and evaluation results

| Check | Recorded result |
| --- | --- |
| [Regression suite on the current layout](docs/handover/FINAL_PROJECT_HANDOVER.md#10-final-verification) | 825 passed, 15 skipped, 1 failed on 19 December 2026. The failure is an outdated opt-in browser test. |
| Synthetic data | 312 checks passed per seed for 42, 7 and 2026. Two optional public-data checks skipped per seed. |
| [Independent model review](docs/ml/ML_READINESS_INDEPENDENT.md) | Dealer risk ROC AUC 0.770. Revenue and demand weighted absolute percentage errors were 22.28% and 17.04%. |
| [Hosted browser checks](docs/sessions/2026-12-18_codex_integrate-final-demo_r4.md) | D0015 and D0088 investigations, session isolation and a complete simulated decision through closure. |

See the [consolidated release checks](docs/sessions/2026-12-18_codex_integrate-final-demo_release.md) for hosted latency and test coverage. These results apply to the recorded synthetic snapshots. The model review found forecast bias and lower-than-nominal interval coverage. The RAG and agent corrections have not been independently retested, and the 50-question benchmark has not been rerun on this release. See [requirement status and open checks](docs/architecture/TRACEABILITY.md).

## 14. Security, governance and known limitations

- Public visitors receive an isolated, temporary practice ledger. Owner records require role credentials. Daily limits protect shared question and Gemini allowances.
- Gemini availability and quotas vary. The app can answer from verified calculations or decline a request. Keep secrets and private artifacts outside Git.
- No real orders, CRM updates, financing decisions or customer outreach occur. A recorded outcome cannot prove an intervention caused a change.
- The demo uses a frozen dataset. It has no production authorization or validation against actual dealer outcomes.

## 15. Repository structure

```text
AgriIntel-AI/
├── README.md, CHANGELOG.md     Entry point and release history
├── CLAUDE.md, AGENTS.md        Instructions for coding agents (read from the root by their tools)
├── conftest.py                 Puts src/ on the import path for tests
├── requirements*.txt/.lock     Python dependencies; .env.example lists settings without values
├── src/                        All application code (import names unchanged: `frontend`, `agents`, ...)
│   ├── frontend/               React application, Python HTTP server and runtime adapters (deployed app)
│   ├── agents/                 LangGraph multi-agent workflow and Gemini integration
│   ├── mcp_server/             MCP server exposing the analytical tools
│   ├── rag/                    Public-document retrieval
│   ├── services/               Commercial analytics, decision storage and shared services
│   ├── models/                 Model training, evaluation and explainability
│   ├── pipelines/              Synthetic data generation and Bronze/Silver/Gold preparation
│   ├── validation/             Independent data-quality and leakage checks
│   ├── contracts/, database/   Typed cross-component contracts and storage paths
│   ├── automation/             Slack daily briefing, alerts and scheduler
│   ├── evaluation/             RAG, LLM, MCP and workflow evaluation scripts and recorded results
│   └── ui/, app.py             Chart and component logic used by the app; app.py is the earlier Streamlit workspace
├── tests/                      Regression, contract, UI and end-to-end tests
├── config/                     Model, playbook and data-generation settings
├── data/manifests/             Public data source manifests (generated data is kept out of Git)
├── artifacts/                  Recorded validation reports, dataset manifests and evaluation evidence
├── deploy/                     Docker images, Azure (Bicep) templates and deployment runbooks
├── scripts/                    Demo launcher, release download and integrity checks
└── docs/                       Documentation, grouped below
```

| Documentation | Contents |
| --- | --- |
| [docs/architecture/](docs/architecture/) | [Architecture](docs/architecture/ARCHITECTURE.md), interface and chat contracts, dependencies, UI design system, [requirement traceability](docs/architecture/TRACEABILITY.md) and [decision records](docs/architecture/adr/) |
| [docs/data/](docs/data/) | [Data contracts](docs/data/DATA_CONTRACTS.md), schema, dictionaries, [partitions and lineage](docs/data/DATA_PARTITIONS_AND_LINEAGE.md), quality audit and readiness reports |
| [docs/ml/](docs/ml/) | [Methodology](docs/ml/ML_METHODOLOGY.md), [evaluation](docs/ml/ML_EVALUATION_REPORT.md), [model selection](docs/ml/MODEL_SELECTION_REPORT.md), independent readiness review and [model cards](docs/ml/model_cards/) |
| [docs/rag/](docs/rag/) | RAG design, public corpus, retrieval evaluation, MCP latency and agent contract |
| [docs/project/](docs/project/) | [Project specification](docs/project/PROJECT_SPEC.md), implementation plan, [progress](docs/project/PROGRESS.md), [insights register](docs/project/INSIGHTS_REGISTER.md) and historical plans |
| [docs/handover/](docs/handover/) | [Final engineering handover](docs/handover/FINAL_PROJECT_HANDOVER.md) and earlier handovers |
| [docs/sessions/](docs/sessions/) | Dated session reports with commands and measured results |
| [docs/screenshots/](docs/screenshots/) | Application screenshots |
