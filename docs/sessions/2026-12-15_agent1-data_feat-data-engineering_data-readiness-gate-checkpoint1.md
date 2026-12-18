# Session 3, checkpoint 2: data readiness gate, first slice (generator 1a.4)

- **Date:** 2026-12-15. **Agent / branch:** agent1-data / `feat/data-engineering`. Merged `origin/docs/data-quality-audit` (lead's validator, reconcile, audit tools, handover) first; one conflict in the insights register (both sides appended rows), resolved by keeping both.
- **Objective:** begin the data readiness gate. ML training and RAG paused. Nothing published or activated.

## Done
- G-14: macro rate and crop paths, noise and scenario shocks are configuration (`macro_*` keys); defaults reproduce the previous path and retail output exactly (test).
- CRM expiry: stalled and long-negotiating opportunities are auto-closed lost after 120 to 400 days (1a.3 left 87% open over 180 days). Generator is `1a.4`.
- `pipelines/gold/profile_crm.py`: CRM lifecycle profile from actual tables (insights T-22, T-23).
- Interview builds on seeds 42, 7, 2026: validator 208 pass / 0 fail / 0 warn / 2 skip, reconcile passed, audit JSON saved (`artifacts/evaluation/data_audit/`).
- Scratch-root retrain and unseen-seed holdout on 1a.4 (T-24); report `docs/data/DATA_READINESS_REPORT.md`; schema requests `docs/project/plans/2026-12-15_data-readiness-schema-requests.md`.
- Tests: 242 passed, 4 skipped.

## Not done (gate not met)
G-01, G-06, G-09, G-15, G-17 and expected-close/quoted-product need lead-owned schema (requests written). G-03, G-04, G-07, R1, R2, G-23 not started. A1-DQ1 (metric service states), A1-DQ1b, table dictionary and diagrams, profiling charts, public-data audit, label-readiness for nine tasks, scenarios S1 to S8 (G-14 now unblocks S1, S2, S8), question coverage, query latency, Copilot verification.

## Deviations from the brief
docs/project/PROGRESS.md and CHANGELOG.md not edited: CLAUDE.md reserves them for the integration lead. README performance row updated.
