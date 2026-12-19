# AgriIntel AI architecture

The [public application](https://agriintel.calmsky-2767d913.northcentralus.azurecontainerapps.io) runs as a single Linux amd64 image on Azure Container Apps. Consumption scaling permits zero or one replica. The React client and Python server share one HTTPS origin. The older Streamlit application remains available for regression tests.

```mermaid
flowchart TD
    UI[React and Plotly] <--> API[Python HTTP adapter]
    API --> Cache[Build and filter scoped dashboard cache]
    Cache --> Reader[Isolated analytical reader]
    Reader --> Data[DuckDB and sealed model outputs]
    API --> Graph[LangGraph workflow]
    Graph <--> Tools[15 MCP tools over stdio]
    Tools --> Data
    Tools --> Search[BM25 and local BGE document index]
    Graph --> Gemini[Optional free project Gemini]
    Graph --> Checks[Evidence and feasibility checks]
    Checks --> API
    API --> Visitor[Temporary visitor ledger]
    API --> Owner[Role protected SQLite ledger]
    Owner <--> Storage[Private Azure Blob Storage]
    API --> Usage[Daily usage counters]
    Usage --> Storage
    Scheduler[Weekday scheduler] --> Slack[Configured Slack briefing]
```

## Runtime inputs

The image includes product, agent and MCP code from the same Git revision. The approved analytical checkout is pinned at `5972952` in `../AgriIntel-Approved-Runtime`. The local demonstration needs the private S42 package and its Python environment there, the prepared `../AgriIntel-RAG/.venv`, an isolated preview at `../AgriIntel-RAG/logs/p04-v2-root` or an existing `logs/demo`, and cached BGE weights for packaging. Use `scripts/demo prepare` and `scripts/demo start` for local deterministic execution. The public service needs none of those local paths after deployment.

At startup the hosted entrypoint reads the private artifact bundle with managed identity, verifies SHA-256 digests, restores the owner ledger and daily counts, and checks the tool inventory and offline retrieval. Cold starts include this work. The analytical reader stays isolated in its own Python process and reuses imported services and immutable model caches. A pointer change invalidates the running product. No endpoint trains models or activates a publication.

## Questions and decisions

The adapter resolves the current chart, filters and recent turns. A simple question can read validated dashboard rows. Investigations use query, research and recommendation agents. Date-filtered public passages provide context only. An optional relevance screen examines combined passages when the playbook requests another search. Model outputs undergo citation, number and scope checks. The browser can poll a signed session's active request and cancel it. Progress includes only allowlisted labels and elapsed time. A follow-up can explain an unexpired recommendation in the same scope and session without issuing a second investigation.

Visitor decisions are temporary. Owner actions require a role key. A review receipt identifies the investigation, evidence and original recommendation. Approval rechecks feasibility. Outcomes are reviewer-entered simulations. Daily question and Gemini budgets use conditional writes to a separate private blob. The alert allowlist is empty. Slack briefing delivery runs on the weekday schedule and is independent of the browser. The first scheduled delivery was confirmed on 18 December 2026.

See the [final handover](../handover/FINAL_PROJECT_HANDOVER.md), [data contracts](../data/DATA_CONTRACTS.md), [interfaces](INTERFACE_CONTRACTS.md), [verification and limitations](TRACEABILITY.md) and [deployment](../../deploy/integrated/README.md).

## Repository structure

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
