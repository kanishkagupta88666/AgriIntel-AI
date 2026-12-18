# 2026-12-16 · P0.3 integration and launch safeguards

Session: P0.3 integration
Branch: `integrate/p03-launch-integrity`
Upstream checkpoints: `7416517`, `8f46391`, `48a5b8a`, `6e9a8f8`
Integrated contract commit: b2368f6

## Objective

Coordinate Copilot's P0.3 contracts and launch safeguards without changing approved candidate files or publishing models.

## Changes

- Added launch-aware filtering to open opportunity and quoted-pipeline feature paths.
- Preserved physical fleet history while hiding product/family until launch.
- Filtered demand history, inventory mart and CRM pipeline mart by launch availability.
- Added model and package integrity verification before service loading.
- Added model `INTEGRITY_MANIFEST.json` and package `INTEGRITY_MANIFEST.json` coverage.
- Added independent launch, artifact-tamper and HTML evidence report tests.

## Verification

- Latest worktree suite: 332 passed, 4 skipped.
- P0.3 model/data launch tests cover unit, replacement, demand, opportunity and PTx populations.
- Read-only HTML evidence report generated at `/tmp/p03_ml_evidence.html`.
- No candidate file, Gold publication, active pointer or model folder was activated.

## Defect decision

The pre-launch manufacturing and ownership defect remains a data limitation. It is not repaired in approved candidate files. The safeguard retains fleet units and age/history but withholds product/family or quoted-pipeline feature visibility until `launched_on`. A separately versioned generator repair needs independent approval.

## Blockers

- P0.3 ML Readiness Gate remains unapproved.
- S5 consumer acceptance and S7 anomaly-remediation remain open.
- Public-market and RAG integration remain separate.
