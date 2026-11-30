# Implementation plan
Execute one gate at a time. Estimates are not promises. First get a vertical slice working on dev data, then generate interview scale; do not spend hours on a single external source.

| Phase | Task | Deliverable and gate |
|---|---|---|
| 0 | Bootstrap | Dedicated repo, local environment inventory, venv, .gitignore, dependencies tested, no secret output; confirm existing files before modifying |
| 1A | Data simulator | Config, schema, seeded event generator, dev Parquet, manifest, integrity tests; actual output verified |
| 1B | Public acquisition | Download/cache first accessible official data, provenance + availability; missing sources recorded, no invented observations |
| 1C | Full-scale build | Generate interview data, run validations, row counts/bytes/time/peak memory if measured; optional stress mode only after core |
| 2 | ETL/warehouse | Silver and gold tables, point-in-time feature checks, hand-verified metrics and query benchmarks |
| 3 | ML/analytics | Logistic vs boosted risk, seasonal naive vs forecast, propensity or labeled rules, attribution, constrained transfer and scenario engine; temporal evaluation with purged label boundaries |
| 4 | RAG | Acquire 15-25 useful public/labeled simulated documents, chunk and index, citations and metadata, test retrieval against hand-authored gold questions and missing evidence |
| 5 | MCP + agents | Real client/server smoke tests, conditional graph, evidence verification, bounded error paths, safe action queue |
| 6 | UI | Three integrated workspaces, shared filters, chart-to-investigation context, approval, real tool trace, no hardcoded metrics |
| 7 | Release | End-to-end smoke test, reproducible setup, actual metrics, limitations, local fallback; optional Tableau exports and cloud only if working |

## Initial execution order
Bootstrap and 1A are the first task. Do not jump to ML/UI. Design data and tests first, generate dev data, inspect measured output. 1B may be run after dev gate and before interview generation; if real indicators become available, pass them to generation in a documented mode or keep them solely as independent context. Do not silently relabel synthetic fallback as public. Avoid live calls during core pipeline run. Timebox external data acquisition; keep a manifest of failures.

## Temporal evaluation
Historical prediction origins: train 2022–2024, validation 2025, test 2026, but discard any origins with label windows crossing partition boundaries, and only score labeled examples whose full outcome window ends by 2026-10-31. Earliest lag-based features require sufficient history. Inference at 2026-10-31 has no observed future labels; report separately from backtest. Compare baselines on identical windows and report PR-AUC/precision@K/calibration, WAPE/MAE, coverage where applicable. Synthetic evaluation is not external business validation.

## Working protocol
At each phase report changed files, exact commands, tests run and passed/failed, actual measured outputs, assumptions, blockers and next action. Update PROGRESS.md and commit only scoped verified changes when authorized. No claims about completed functionality without execution evidence. Keep core local and minimize dependencies.
