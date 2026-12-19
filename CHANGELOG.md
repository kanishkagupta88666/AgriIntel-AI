# Changelog

## 19 December 2026 · Project closure (v1.0.0)

- Added the [final engineering handover](docs/handover/FINAL_PROJECT_HANDOVER.md) with architecture, evaluation, operations, restore steps and an artifact inventory with checksums.
- Marked earlier handovers and design documents as historical and corrected statements that had since been resolved. Findings and limits are unchanged.
- Recorded the first scheduled Slack briefing and the regression results on the `src/` layout.
- No application, model, data or Azure change. The live image is still r5, built before the reorganization.

## 18 December 2026 · Repository reorganization

- Moved all Python and React code under `src/` without renaming packages ([#24](https://github.com/kanishkagupta88666/AgriIntel-AI/pull/24)) and grouped the documentation ([#23](https://github.com/kanishkagupta88666/AgriIntel-AI/pull/23)).

## 18 December 2026 · Integrated Azure demo r5

- Reuse the analytical reader, warm it alongside MCP, consolidate document screening and bound question and provider waits.
- Show real progress and cancellation in Copilot. Keep provenance and validation in Details. Reuse saved evidence for recommendation explanations.
- Consolidate the data, product and agent sources and their evaluation history. Document the [verified deployment and remaining limits](docs/sessions/2026-12-18_codex_integrate-final-demo_release.md).

## 2026-12-18 · Azure deployment preparation

- Added a hosted startup wrapper for the approved image with a durable private ledger, optional Gemini and allowlisted Slack alerts, plus an offline container replacement check.
- Added staged Azure templates and scripts. Corrected the proposed startup probe and region in the runbook.

## 2026-12-18 · Integrated image for local review

- Added the [Linux amd64 build, private bundle loader and isolated smoke test](deploy/integrated/README.md) for the existing React and MCP application.
- Added protected container startup, offline index readiness and private artifact integrity checks. Kept the local launch path and existing sample walkthrough.

## 2026-12-17 · Integrated synthetic demonstration

- Connected both React Copilot surfaces to the pinned workflow, shared conversation history, request cancellation and persisted investigation summaries. Preserved the five-chart dashboard and Streamlit fallback.
- Added evidence-backed Plotly dispatch for all eight types, applicability masking, stage ordering, period labels, concise excerpts and detailed limitations.
- Enforced feasibility, original evidence, credential checks, separate finance resolution and manager revalidation in the simulated decision ledger. Covered failure rollback and valid completion.
- Added the [local launcher and operating guide](docs/handover/FINAL_DEMO.md), daily local monitoring, [synthetic screenshots](docs/screenshots/final/) and focused browser tests. Updated the Playwright lifecycle and navigation waits.

**P0.3 · 16 December 2026 · APPROVED FOR RAG AND MCP INTEGRATION — SUBJECT TO DOCUMENTED CAPABILITY LIMITATIONS.** [Independent decision](docs/ml/ML_READINESS_INDEPENDENT.md) · [Verification and isolated preview](docs/sessions/2026-12-16_independent-ml-closure.md). Runtime 5972952 with s42-v2-a3ef88e10f7e only. Shared 1a.2 remains active. No production or activation approval. Earlier entries are historical.

## 2026-12-17 (isolated React product checkpoint)

- Recorded the owner's approval of the React design at `1062dbc`. Streamlit remains the fallback.
- Connected the existing approved v2 analytical services, added priced financing what-if controls and exposed the pinned source, runtime and artifact versions.
- Preserved forecast applicability, scope restrictions, parts-only growth and withheld win-back likelihood. Copilot and live playbook verification remain pending.

### Implementation handover recorded · P0.3-R4

- Tracked the feature-branch mart verification and scenario bounds changes without importing code into integration.
- Recorded the Data, ML and fresh-session handovers at ac5770c. The independent report remains the decision record until re-verification.

Maintained by the integration lead on `main` (see CLAUDE.md, Parallel ownership).

## 2026-12-16 (P0.3 independent implementation review)
### Prepared
- Independent P0.3 ML evaluation and commercial-acceptance protocol.
- Typed P0.3 service contracts for demand, dealer comparison, trade, scenario, CRM conversion, opportunity ranking and explanations.
- Independent launch chronology and artifact-integrity regression tests.

### Not approved
- P0.3 ML Readiness Gate remains blocked pending calibration, commercial-use, launch-safeguard and compatibility evidence.

## 2026-12-16 (generator 2.0 independent data gate)
### Approved
- Synthetic generator 2.0 candidate is approved for ML development only. No model training, activation or publication occurred.

### Verified
- Three candidate seeds pass package checksums, strict v2 validation and reconciliation.
- Seed 42 passes independent temporal integrity and deterministic table comparison.
- Nullable integer validator accepts legitimate null/whole values and rejects fractional values.

## 2026-12-16 (data-contract-v2 strict readiness)
### Added
- Strict `--strict-v2` validation requiring all mandatory G-01, G-05, G-06, G-09, G-15 and G-17 tables and capability fields.
- Private GitHub Release download helper and synthetic-bundle verification tests.

### Integration
- PR #18 conflict reconciliation push `029d123`.
- PR #19 strict schema handoff push `e06ee42`.
- PR #16 and PR #17 remain independently coordinated; no merge approval or dataset activation performed.

## 2026-12-16 (schema v2 handoff)
### Added
- Optional, backward-compatible schema contracts for CRM activity, close-estimate revisions, quoted/purchased product separation, financing offers and executed terms, synthetic costs, allocation windows and dealer fulfillment, and product launch dates.
- Independent validators and fixture tests for every schema extension.
- Typed index publication metadata, dataset release metadata, governed query and growth-opportunity contracts, and the five Codex chart types.
- Independent 50-question benchmark JSON and dataset-release checksum/verifier.
- Private release preparation documentation; no candidate artifact uploaded or activated.

## 2026-12-15 (independent generator 1a.4 readiness gate)
### Blocked
- Publication of generator 1a.4 remains blocked by open G-01, G-03, G-04, G-06, G-07, G-09, G-15, G-17 and G-23 requirements, plus missing expected-close revisions and original-quoted-product history.

### Verified
- Independent seed 42/7/2026 interview builds pass 208 validator checks and reconciliation; targeted audit and temporal suites pass.
- Raw macro storage is separated from strict historical visibility by `validation.leakage.truncate()`.

## 2026-12-15 (data-quality remediation, lead)
### Fixed
- G-10: synthetic macro values reach historical features only after their month ends and never after history end; unclassified tables are refused by `truncate()`.
- G-22: the validator now loads and checks `upgrade_purchase` and `synthetic_macro_scenario` (208 checks, was 189).

### Added
- `validation/reconcile.py`: financial, ownership and stock-ledger identities; interview seeds 7 and 2026 validated and reconciled.
- G-16 evidence states in `contracts/models.py` (additive; existing evidence IDs unchanged).
- ADR 0004: governed `query_metrics`, `find_growth_opportunities`, `get_action_outcomes`; the 11 tools stay.
- Scenario S3 results; readiness-by-dimension matrix for the 136 questions; concrete agent tasks A1-DQ1 to A3-DQ3.

## 2026-12-15 (models)
### Added
- Dealer risk (logistic) and revenue (XGBoost) models with SHAP explanations and shortfall ranking (Agent 1).

### Fixed
- `validation.leakage.check_split_assignment` no longer false-fails a correct frame under pandas 3.

## 2026-12-15 (interview snapshot)
### Added
- Interview-scale snapshot (Agent 1): 1,717,914 rows, validated on three seeds, now the active snapshot.

## 2026-12-15 (data-quality audit)
### Added
- `validation/dataset_audit.py`: read-only audit of inventory, missingness, coverage, realism and target-miss labels; 3 fixture tests.
- `docs/data/DATA_QUALITY_AUDIT.md`: dataset inventory, generation methodology, missing-data policies, realism findings, target-miss cause, ML suitability, public source quality, robustness scenarios, gaps G-01 to G-21 and evaluation plan.
- `docs/data/DATA_QUESTION_COVERAGE.md`: 136 commercial questions with data requirements and answerability status.
- Audit and validation reports for dev seeds 42, 7, 2026 and an interview seed-42 scratch build in `artifacts/evaluation/data_audit/`.

### Changed
- Traceability rows DQ-01 to DQ-14; launch plan extension for all three agents and the lead; insights I-08 to I-12, P-02 to P-04, T-16 to T-18; README status, 8.1, 22.3 and tree.
## 2026-12-15 (metric service)
### Added
- Metric service (Agent 1): sales metrics, dealer performance and inventory health over the published snapshot.

## 2026-12-15 (snapshot publisher)
### Added
- Gold DuckDB snapshot publisher (Agent 1): validates first, read-only build folder, atomic `active.json`, `is_historical_receipt` flag.

## 2026-12-15 (generator fix)
### Fixed
- Synthetic generator 1a.2 (Agent 1): persistent engine-hour usage, held transfers, `days_at_dealer`, targets through the forecast horizon. Dev build passes validation on three seeds.

### Changed
- Engine-hours regression test is no longer expected to fail.
- `.gitignore` covers the shared index, model and operational-store folders.

## 2026-12-15
### Added
- Validator checks (PR #6): time at the current dealer, transfer holding period, target coverage of the forecast horizon, and a floor on the declared horizon.

### Changed
- The 25% same-day transfer limit can be changed only from the validator's command line, never from a dataset manifest.
- Agents push their own feature branch after each task; only the integration lead removes `xfail` markers.

## 2026-12-13
### Added
- Canonical `.gitignore`. It is ordered as ignore rules, then exceptions, then never-track rules, so secrets, browser auth state and caches always take precedence over exceptions.
- Shared, sanitized `.claude/settings.json` with the project plugin set.
- Documentation protocol and shared-configuration rules in `CLAUDE.md`.
- `docs/sessions/` with the first session report.

- `README.md`: the confirmed v2.0 specification, committed unmodified and then updated with audited status.
- `docs/architecture/INTERFACE_CONTRACTS.md`, `docs/architecture/DEPENDENCIES.md`, `docs/project/INSIGHTS_REGISTER.md` and `docs/project/plans/2026-12-13_parallel-launch.md` (proposals awaiting approval, except the register).

- `requirements.txt`, `requirements-dev.txt`, `requirements.lock`: one dependency set for every worktree.
- `contracts/models.py`: typed models shared by all workstreams, with 18 tests.
- `.claude/skills/agriintel-gate/`, `scripts/gemini_smoke.py`, `.env.example`.
- `docs/architecture/adr/` 0001 to 0003: data contract rulings, ownership and validator independence, dependencies and runtime LLM.

- `docs/architecture/TRACEABILITY.md`: every README v2.0 requirement with owner, source, evidence and blocker.

### Changed
- Pull requests #1 to #4 merged to `main`. Worktree `AgriIntel-Product` created.
- C0.3 (two stock ages, realistic transfers) and C0.4 (targets follow the forecast horizon) clarified by the project lead.
- Contract rulings C0.1 to C0.5 decided.
- `validation/` belongs to the integration lead, not Agent 1.
- `docs/project/PROJECT_SPEC.md`, `docs/project/IMPLEMENTATION_PLAN.md`, `docs/architecture/ARCHITECTURE.md` and `docs/data/DATA_CONTRACTS.md` aligned with README v2.0.

### Notes
- No application features yet. The merged baseline is not validated: the synthetic dataset fails independent validation.
