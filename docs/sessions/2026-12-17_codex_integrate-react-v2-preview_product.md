# Approved React product on the frozen v2 preview

**Session** 2026-12-17 · Codex · `integrate/react-v2-preview`

The user approved the visual baseline at `1062dbc` on `feat/react-product`. This checkpoint combines that lineage with the independent integration record through `f95b3be`. The approved layout, navigation, colors, CSS, palettes, chart renderers, components, Inter typography and responsive breakpoints carry forward. The integration adds v2 data labels and provenance, forecast limitations, bounded pricing and financing controls, replacement population views, the withheld win-back queue and dialog focus restoration. Streamlit remains the fallback.

## Git and shutdown inventory

- `origin/main` was `fe6cf4b`. PRs [#16](https://github.com/kanishkagupta88666/AgriIntel-AI/pull/16) and [#17](https://github.com/kanishkagupta88666/AgriIntel-AI/pull/17) hold the Product and Connect work already in the approved React lineage. Their open PRs remain available. The Product checkpoint reconciles the two content conflicts in README and PROGRESS and preserves the lead's full requirement status and both workstreams' history.
- [#18](https://github.com/kanishkagupta88666/AgriIntel-AI/pull/18) (agent instructions) and [#19](https://github.com/kanishkagupta88666/AgriIntel-AI/pull/19) (verified data handover and independent closure) were open against main and GitHub reported both as mergeable. The checkpoint includes #19 by ancestry. The source runtime and handover remain on the Data branch (`5972952`, `ac5770c`, shutdown at `4a3665e`).
- [#20](https://github.com/kanishkagupta88666/AgriIntel-AI/pull/20) conflicted with the current Data tip in README, the insights register and traceability. [#21](https://github.com/kanishkagupta88666/AgriIntel-AI/pull/21) conflicted in the insights register, traceability, and the commercial, opportunity and prediction services. These branches retain older reconciliation and launch-integrity work. The reviewed runtime is consumed at its exact commit in a separate detached worktree. The earlier branches remain open.
- `feat/agentic-rag` is separate. The RAG handover at `b06f283` records partial implementation against v1a.2. No v2 Copilot or playbook work was resumed. The unmerged feature branch and its artifacts remain available.
- Compared local worktree status, remote heads, open PRs and recorded shutdown inventory. The four local Product screenshots and three detached session worktree edits are still present, and the seven temporary worktree entries are prunable. All 185 files in the project shutdown inventory and 592 files in the owner-only verification inventory matched their checksum lists. Existing local worktrees and evidence were retained.

## Frozen pairing

| Component | Identity |
|---|---|
| Synthetic warehouse | `syn-interview-s42-v2.0-3a0ed2a85d`, 3,214,774 rows across 26 business tables, cutoff 2026-10-31 |
| Runtime and independent approval | `5972952` and `d25be7d` |
| Model package | `s42-v2-a3ef88e10f7e`, 58 verified inventory entries |
| Mart | `marts-3a0ed2a85d-3dbd6594`, ten verified mart tables |
| Local app | `http://127.0.0.1:3000/`, Product integration worktree |
| Preview writes | Local SQLite under `logs/approved-v2-preview/ops/` |

The warehouse SHA-256 was `0f4da32705bb35c4add152f02862ed2e6a1e6b807c90da98bd5531b7480029c5`. The model SHA256SUMS digest was `a3ef88e10f7e4d128d5054c1cc70c9a00acc0a3015e8127c7646a292e57cafd1`. Shared Gold's active pointer matched the shutdown copy byte for byte, SHA-256 `5711ec09e4b11a2e99609080839b351f664625f99de871838a299a4d47650da2`. The preview uses a read-only warehouse link, private copies of models and marts and its own pointer. No analytical assets or credentials belong in Git. No dataset generation, training, publication or production activation was performed.

`frontend/preview.py` invokes the reviewed Data interpreter for C4. `frontend/server.py` serves the compiled Vite app, a bounded scoped dashboard cache, an isolated scenario endpoint and the existing local decision adapter. Requests for the v2 build require the reviewed runtime. The live investigation provider remains disabled in this mode. `frontend/src` renders data and the accompanying limitations. `frontend/test_v2_preview.py` compares API responses with independent DuckDB queries and calls to the exact service runtime.

## Results

| Check | Actual result |
|---|---|
| Vite and TypeScript production build | Passed with the existing Node and lockfile. Package install reported zero vulnerabilities. |
| Repository suite with artifact-generating fixtures deselected | 338 passed, 6 skipped, 46 deselected. Three of the initially deselected fixture-free tests subsequently passed. The other 43 would run generators or training fixtures. Four skips were local public data dependencies. Two snapshot-dependent skips were covered by the published fallback run. |
| Streamlit fallback against existing published v1a.2 | 6 passed, including the published dashboard and independent SQL. Browser outputs were directed to a temporary folder. |
| React and v2 Product tests | 13 passed, including seven existing tests with an isolated and explicitly labelled fixture provider, five rejected scenario inputs, and Chrome against the sealed preview on port 3000. |
| Dependencies | `uv pip check --python .venv/bin/python` passed in the Product integration and reviewed runtime environments (140 each). The Product Playwright environment passed with 142 packages. |
| Seed-42 independent validation | 312 passed, 0 failed, 0 warnings, 2 optional skips. Independent reconciliation passed. |
| Mart and scenario closure checks | Sealed mart reuse, rejection of missing files and altered identities, 20 invalid scenario calls and four valid controls passed. |
| Browser coverage | All nine destinations, desktop widths 1920, 1440, 1280 and 1024 and mobile width 390. Verified labels, focus return, Inter load, no horizontal page overflow, filter changes, hover, expanded chart, dealer drill-down, CSV content, stale provenance, unavailable feeds, empty decisions, and recovery after a deliberately aborted request. No unexpected Chrome console or page errors. |
| Local loading | First visible chart in 3.40 s on the first all-dealer request, 0.15 s on its reload. The successful verification rerun measured 0.47 s loading an already cached scope and 0.11 s on reload. These are individual local Chromium timings. |
| Source checks | Ruff passed for the Python adapter and tests. Diff whitespace checks passed. The staged tree contained no key patterns or tracked warehouse, model or ledger files. The ancestry scan surfaced a known fake key literal in a test at `6319908` that was removed by `ef8cd52`; no history was rewritten. |

Representative commands are `npm --prefix frontend ci`, `npm --prefix frontend run build`, `python -m pytest tests -q -rxs` with collection excluding the `dev_models_root`, generated `tiny`, Gold `bronze` and synthetic generator cases, and `python -m pytest frontend/test_v2_preview.py frontend/test_product.py -q -s` with the preview, runtime and Chrome paths. The approved dataset was validated with `validation.run --strict-v2` and `validation.reconcile`. `scripts/check_ml_reuse.py` and `scripts/check_ml_closure.py` ran from the reviewed runtime with `W` and `P` resolving to the frozen warehouse and package.

### Commercial checks on synthetic data

- August–October 2026, all dealers: retail USD 480,583,753.58, wholesale USD 340,433,932.00, target USD 443,066,877.56, and 108.5% attainment displayed. T02 combine retail was USD 11,913,051.15. Browser filters and underlying aggregate SQL agreed.
- The October 25 inventory snapshot had 1,475 units. The UI displays the trailing-sales supply proxy and warns when the denominator is missing.
- The adapter matched the reviewed ranking, 105 territory-family demand rows and the displayed parts and withheld win-back rows. D0000's point forecast for the next three months was USD 4,699,225.92, with a projected target gap of USD 1,190,481.25. Its SHAP display explained the fitted risk model. The risk ordering score has a distinct definition.
- The +2% price and +1-point financing case matched every row and assumption evidence record of the scenario service. The result estimates sensitivity under stated elasticities.
- Decision approval, assignment, completion, outcome and feedback persistence passed using the existing isolated fixture workflow. The frozen preview's queue was empty. A genuine evidence-backed proposal and its observed outcome require the independently verified playbook and investigation integration.

### Browser screenshots

All 14 files in [React v2 captures](../screenshots/react-v2/) use synthetic demonstration data. Start with [desktop Command Center](../screenshots/react-v2/synthetic-v2-command-desktop.png), [mobile Command Center](../screenshots/react-v2/synthetic-v2-command-390.png), [dealer forecast](../screenshots/react-v2/synthetic-v2-dealer-forecast-desktop.png), [pricing and financing scenario](../screenshots/react-v2/synthetic-v2-scenario-desktop.png), and [inventory on mobile](../screenshots/react-v2/synthetic-v2-inventory-mobile.png). The earlier fixture captures remain under `docs/screenshots/react/`.

## Remaining dependencies

The preview stops before RAG, MCP and LangGraph. Public vintages and regional coverage, competitive research, supported action playbook and trade approvals, operating roles and consent, mature outcome evaluation and production decisions are open. Forecasts, applicability, growth, replacement, PTx, win-back and scenario restrictions follow the [independent ML report](../ml/ML_READINESS_INDEPENDENT.md). Browser keyboard and layout checks cover the named interactions. Screen-reader and native-device testing and statistically representative performance measurements remain future work. No routine user input is needed to run the local preview.
