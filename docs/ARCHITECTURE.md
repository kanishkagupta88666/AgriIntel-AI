# Architecture — local-first, Mac-compatible
Status: target architecture, aligned with README v2.0 (sections 7 to 20) on 2026-12-13. README wins any conflict. Nothing in the diagram below Silver is built. Interfaces: `INTERFACE_CONTRACTS.md`. Versions: `DEPENDENCIES.md`.

```mermaid
flowchart TD
 P[Public data and source manifest] --> B[Bronze: immutable raw files]
 S[Seeded event simulator] --> B
 B --> V[Silver: validation and normalized Parquet]
 V --> G[Gold: DuckDB views and feature tables]
 G --> M[Risk, forecasts, propensity and optimization]
 D[Public documents and labeled simulated policies] --> R[Parse, chunk, embed, BM25 and vector index]
 G --> X[Shared analytical services]
 M --> X
 R --> X
 X --> U[Streamlit / Plotly workspaces]
 X --> T[FastMCP server]
 T <--> A[LangGraph MCP client and conditional workflow]
 A --> Q[Deterministic evidence validation]
 Q --> U
 U --> H[Human approval and local action store]
 G --> E[Optional Tableau extracts]
 J[Scheduled monitoring] --> X
 Q --> N[Alert history and optional Slack]
 H --> O[Outcome tracking and feedback]
```

## Decisions
- Python 3.11 or 3.12 after Mac environment and package compatibility check. Use one venv, pinned tested dependencies; avoid Docker, Spark, cloud, and FastAPI as initial requirements. DuckDB/PyArrow/NumPy provide local columnar processing. PySpark optional only after measured core performance.
- Parquet is the source of truth for structured data; DuckDB reads files and materializes small gold tables. Use separate short-lived read-only connections after build; action store is SQLite to avoid competing DuckDB writers. Build artifacts in temporary paths then atomically publish. Dashboard and MCP use same service functions and metric definitions.
- Streamlit + Plotly primary UI, optional Tableau CSV/Hyper extract export after core. No dependence on Tableau or Power BI MCP.
- Use XGBoost with a logistic baseline. It needs the `libomp` system library on macOS; if that is unavailable, use sklearn HistGradientBoosting and label it. SHAP for actual supported fitted model, otherwise clearly label alternative feature attribution. Forecast seasonal naive plus lag-based model, using time-safe recursive or direct horizon features.
- Small document corpus: sentence embeddings + BM25 with reciprocal rank fusion. FAISS optional; exact normalized vector cosine with NumPy acceptable and simpler at this scale. Do not call keyword-only retrieval hybrid. Cache models and index. Prefer existing approved LLM API, configured via environment; API unavailable => clearly labeled deterministic evidence report, not live generative agent success.
- FastMCP implementation must use actual MCP client-server calls (stdio for local demo); separate server and client modules; test initialize, list tools and call. LangGraph routes by intent across three runtime agents (Query & Analytics, Context & Research, Commercial Recommendation); each calls tools through the client and is skipped when not needed. Use typed state, conditional routing, bounded calls, max two validation retries, explicit failures. Audit tool name, arguments sanitized, duration, evidence IDs, result/error. Do not label ordinary Python function calls as MCP.
- Read tools expose scoped parameterized views, not arbitrary unrestricted SQL. RAG filters source type, geography and date before ranking; documents are untrusted content, not instructions. Numeric claims reference typed tool results and deterministic calculations. Approval is separate from read-only analysis; simulated action store supports idempotent action IDs and audit history.

## Interface contracts
Shared filter object: as_of_date, territory_id?, dealer_id?, product_family?, hp_band?, period_start?, period_end?. Validate IDs and dates. Each analytical response includes metrics with unit, period, scope, source_kind, evidence_id, data_build_id. Forecast responses include horizon, point estimate, optional interval and model ID. Retrieval returns doc_id, chunk_id, title, publication date, page/section, URL where applicable, synthetic flag, excerpt. Recommendations contain playbook action ID and version, subject IDs, owner role, action, evidence IDs, value_type, value and uncertainty/assumptions, constraints, status. No unsupported citations or missing scope.

## Minimal layout (create modules only when used)
```
CLAUDE.md  PROJECT_SPEC.md  IMPLEMENTATION_PLAN.md  PROGRESS.md
app.py  requirements.txt  .env.example  .gitignore
config/  data/{bronze,silver,gold,knowledge_base}/
pipelines/  database/  models/  rag/  services/
mcp_server/  agents/  contracts/  ui/  automation/  evaluation/  tests/  artifacts/  docs/
```
Generated data, caches, trained models and credentials excluded from Git by default. Commit configs, scripts, source manifest metadata (without secrets), small licensed fixtures, tests and measured evaluation summaries. Optional artifact releases separately after license review.
