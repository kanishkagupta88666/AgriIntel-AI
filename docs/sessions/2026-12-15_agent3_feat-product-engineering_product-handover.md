# 2026-12-15 · agent3-product-handover

Codex on feat/product-engineering, starting at ef8cd52 in the existing cloud checkout. The Mac product worktree and published data root were absent. No new worktree, model training, data generation pipeline, merge or history rewrite. Used a separate temporary Python 3.12 test environment for missing dependencies and system Chromium. No dependency declarations or canonical configuration changed.

## Objective and implementation

Continue the three Streamlit workspaces under P-01–11, using the existing services. See ui/README.md for ownership and automation/README.md for scheduler, deployment and recovery instructions. Updated the product rows and launch instructions in README.md and the product rows of docs/architecture/TRACEABILITY.md.

- c6e55e8 fixes fresh feasibility after modification, late deferral retries, forecast labelling, missing series groups and duplicate Slack transport. Five initial regression failures, then 97 passes and two snapshot skips. The evaluator runs outside the SQLite lock and its result must still match the most recent edit at append time. Reassessment alone cannot clear the lock.
- app.py and ui/ add shared navigation and filter reset, responsive metrics, dealer detail, forecast drill-down, signed SHAP, reconciled shortfall, provenance, exports, observation replay, stale submission guards and storage recovery. The Copilot defaults to agents.workflow.investigate when installed. Browser responses are explicitly invented deterministic fallbacks.
- automation/schedule.py is a host-scheduled hourly entry point with local civil time, immutable dated briefing, deduplicated detection and opt-in notification. Transport tests intercepted sends. No external Slack write.
- docs/screenshots/01–09 are Playwright captures of fixture and empty states. Desktop 1440 × 1000, phone 390 × 844. Reviewed dashboard, Copilot, hover, data health and mobile layout. Existing published-data captures predate this work.

## Validation and findings

- git fetch, git worktree list, gh pr list, git diff --check and scanner checks. Two historical pattern matches in the same redaction test at introduction 6319908 and removal ef8cd52. No current literal. Reported in PR #16 for Copilot review.
- git archive origin/main services contracts database at 613e7d7 into a temporary directory. Direct import of services.predictions raised a circular ImportError. The public services.metrics import worked. A temporary Streamlit AppTest against these actual C4 functions and invented Parquet inputs verified ranking, forecast values, waterfall and SHAP. This is interface evidence only.
- Playwright exposed asynchronous rendering of the recommendation and territory KPI. Tests now wait for the elements and changed metric before asserting. Hover verification checks the displayed unit in Plotly's unified hover layer. Published data tests require the missing warehouse.
- No change to Bronze/Silver/Gold, physical partitions, lineage or ML splits. No measured model performance or business impact claim. In the invented August–October 2026 browser case the aggregate exceeded plan despite an individual dealer missing target. Territory leads should inspect dealer dispersion. This checks display behavior only. Thresholds remain assumptions and before/after observations cannot prove uplift.

## Remaining dependencies

Recheck with the signed-off publication, validated model versions and actual C7 workflow. Request approved C4 CRM stage counts, five shared ChartSpec extensions and the trusted C5 edit evaluator. Do not substitute mock approvals. Independent historical model replay, scheduled agent investigations, live Slack and hosted recovery exercises remain open. No Copilot approval assumed.

Combined gate · python -m pytest tests/ui tests/services tests/contracts tests/e2e -q -rs · 138 passed, 2 skipped in 53.78 s. Both skips require the published warehouse. All six Playwright fixture and empty-state tests passed.

## Follow-up checkpoint

Scheduler runs now hold a host lock and append correlated sanitized start and finish events. Local monitoring records escalation and resolves only on measured recovery, including when Slack is disabled. The ledger replay shows events known through the UTC cutoff and suppresses late or immature outcomes. No change to model evaluation. The same combined command passed 141 tests with two published-data skips, including all six browser flows.

Visual review of the approval capture found a stale queue until reload. Refresh on save, persist the confirmation once and use a stable proposal label with the build ID. Browser verification now requires the assignment action and the absence of the previous Approve button before capture.

Final focused run · python -m pytest tests/ui/test_app_live.py tests/e2e/test_workflow.py -k "validated_recommendation or full_workflow or modified_proposal" -q · 3 passed, 14 deselected. Inspected capture 03 for consistent approved state.
