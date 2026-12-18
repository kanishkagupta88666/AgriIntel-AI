# Session: P0.3 ML remediation before independent approval

- **Session ID / date:** p03-ml-remediation, 2026-12-16
- **Agent / branch:** Agent 1, `feat/data-engineering`
- **Objective:** owner's ranking decision, out-of-distribution safeguards, explanation serving, honest dispositions, handover. **ML Readiness Gate: NOT APPROVED. Nothing published or activated.**

## Changes
| Path | Purpose |
| --- | --- |
| `models/applicability.py`, `applicability_build.py` | statuses, actions, coverage evidence, immutable `applicability-*` folder |
| `services/predictions.py`, `commercial.py`, `opportunities.py` | apply statuses; two ranking views; `explain_score` on demand; `explain_forecast` |
| `models/opportunity_run.py` | ranker statuses; no growth value outside the training range; saved inputs for explanations |
| `docs/architecture/adr/0005-*` | ranking and applicability decision, preserved weighted experiment |

## Decisions, data and insights
ADR 0005; insights T-53, T-54. No model retrained or re-selected, no dataset generated or changed, no new test-set tuning. The policy was chosen from validation coverage; inspected test rows are shown for description.

## Commands
`python -m models.applicability_build`; `python -m models.opportunity_run`; `python -m pipelines.gold.marts --root <preview>`; `python -m models.study.documents`; `python -m models.study.report`; `python -m models.study.package`.

## Verification
`pytest tests -q`: 338 passed, 4 skipped (public files not downloaded). On the preview bundle, on-demand contributions equal the stored ones for the four model rankers, and revenue and demand contributions add up to the model output. Coverage table: evaluation report. Report not visually checked in a browser.

## Limitations
Few flagged validation rows; 0.5 threshold floor is an assumption; inactivity features remain left-censored; PTx explanations beyond the top 500 are unavailable; expected shortfall unvalidated.

## Requests for the integration lead
1. C4: `rank_risks` order is now expected shortfall (columns unchanged; that column is a provisional score); new `explain_forecast`, `explain_score`; `rank_priorities` columns changed; ranker results add `applicability`, `applicability_reason`; pointer field `applicability_id`.
2. Independent verification of policy, thresholds and package; sealed confirmation datasets as previously requested.
3. docs/project/PROGRESS.md and CHANGELOG.md reconciliation.
