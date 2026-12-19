# AgriIntel AI

AgriIntel AI helps agricultural equipment sales teams find dealers at risk of missing their targets, understand the evidence and decide what to do next.

**[Open the live demo](https://agriintel.calmsky-2767d913.northcentralus.azurecontainerapps.io)** · No sign-in needed. The first visit can take about a minute to start.

![Command Center showing synthetic retail sales, dealer priorities and charts](docs/screenshots/final/synthetic-v2-dashboard.png)

> Independent demo, not affiliated with AGCO. All commercial data is synthetic, forecasts are provisional and decisions are simulated.

## What it does

- **Command Center:** compares sales with targets and ranks the dealers that need attention.
- **AI Copilot:** answers questions about charts and dealers, with evidence. Try *"Why is D0015 highlighted for priority review?"*
- **Decision Center:** records simulated approvals, owners and outcomes. A person always decides.
- **Slack briefing:** posts a summary every weekday morning.

## How it works

Three LangGraph agents use 15 MCP tools to combine sales data, model forecasts and 27 public documents. Every figure is checked before it is shown.

**Built with:** Python, DuckDB, scikit-learn, XGBoost, SHAP, LangGraph, MCP, Gemini, React, Docker and Azure.

## Run the sample locally

Needs [uv](https://docs.astral.sh/uv/), Node.js 22.12+ and, on a Mac, `brew install libomp`. No credentials required.

```sh
uv venv --python 3.11
uv pip install --python .venv/bin/python --require-hashes -r requirements.lock
npm --prefix src/frontend ci && npm --prefix src/frontend run build
PYTHONPATH=src .venv/bin/python -m frontend.server --sample
```

Open <http://127.0.0.1:3000>. The sample uses test data and scripted answers. The full application needs [private files](docs/handover/FINAL_PROJECT_HANDOVER.md#8-reproducibility).

## Learn more

| Topic | Link |
| --- | --- |
| Full project guide | [Final engineering handover](docs/handover/FINAL_PROJECT_HANDOVER.md) |
| Architecture and code layout | [Architecture](docs/architecture/ARCHITECTURE.md) |
| Data | [Schema](docs/data/DATA_SCHEMA_V2.md) · [Lineage](docs/data/DATA_PARTITIONS_AND_LINEAGE.md) |
| Models | [Independent review](docs/ml/ML_READINESS_INDEPENDENT.md) · [Model cards](docs/ml/model_cards/) |
| Document search and agents | [Evaluation](docs/rag/RETRIEVAL_EVALUATION.md) · [Agent contract](docs/rag/AGENT_CONTRACT.md) |
| Deployment | [Azure runbook](deploy/integrated/README.md) |
| Test results and known limits | [Final verification](docs/handover/FINAL_PROJECT_HANDOVER.md#10-final-verification) |
| Screenshots | [Gallery](docs/screenshots/final/) |
| History | [Changelog](CHANGELOG.md) · [Progress](docs/project/PROGRESS.md) |
