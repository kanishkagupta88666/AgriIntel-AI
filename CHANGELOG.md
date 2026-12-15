# Changelog
Maintained by the integration lead on `main` (see CLAUDE.md, Parallel ownership).

## 2026-12-15 (agent instructions, lead)
### Added
- `AGENTS.md` and `.github/copilot-instructions.md`: ownership from 2026-12-15 (Claude: Data and ML; Codex: product engineering; RAG paused; integration lead) and the shared rules.
- `playwright==1.66.0` in `requirements-dev.txt` (lock regenerated; only `playwright` and `greenlet` added), requested by product engineering for the browser tests.

## 2026-12-15 (models)
### Added
- Dealer risk (logistic) and revenue (XGBoost) models with SHAP explanations and shortfall ranking (Agent 1).

### Fixed
- `validation.leakage.check_split_assignment` no longer false-fails a correct frame under pandas 3.

## 2026-12-15 (interview snapshot)
### Added
- Interview-scale snapshot (Agent 1): 1,717,914 rows, validated on three seeds, now the active snapshot.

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
- `docs/INTERFACE_CONTRACTS.md`, `docs/DEPENDENCIES.md`, `docs/INSIGHTS_REGISTER.md` and `docs/plans/2026-12-13_parallel-launch.md` (proposals awaiting approval, except the register).

- `requirements.txt`, `requirements-dev.txt`, `requirements.lock`: one dependency set for every worktree.
- `contracts/models.py`: typed models shared by all workstreams, with 18 tests.
- `.claude/skills/agriintel-gate/`, `scripts/gemini_smoke.py`, `.env.example`.
- `docs/adr/` 0001 to 0003: data contract rulings, ownership and validator independence, dependencies and runtime LLM.

- `docs/TRACEABILITY.md`: every README v2.0 requirement with owner, source, evidence and blocker.

### Changed
- Pull requests #1 to #4 merged to `main`. Worktree `AgriIntel-Product` created.
- C0.3 (two stock ages, realistic transfers) and C0.4 (targets follow the forecast horizon) clarified by the project lead.
- Contract rulings C0.1 to C0.5 decided.
- `validation/` belongs to the integration lead, not Agent 1.
- `PROJECT_SPEC.md`, `IMPLEMENTATION_PLAN.md`, `docs/ARCHITECTURE.md` and `docs/DATA_CONTRACTS.md` aligned with README v2.0.

### Notes
- No application features yet. The merged baseline is not validated: the synthetic dataset fails independent validation.
