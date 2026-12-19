# P0.4 Product-owned defects and contract changes

> **Historical record.** The decision store now refuses approval while prerequisites are open (`tests/ui/test_final_gate.py`, `tests/agents/test_evaluation_tools.py`). Current state: [final handover](FINAL_PROJECT_HANDOVER.md).

From the RAG, MCP and LangGraph workstream, 2026-12-17. Nothing below was edited by this workstream.
Source evidence: verification commit `8cffb72` (`docs/P04_REMEDIATION.md`).

## 1. Critical: the decision store ignores unresolved prerequisites

- **File:** `services/ops_store.py`: `record_decision` (approve), `advance` (`assign_owner`, `complete`), both through `_append` inside `_tx`.
- **Defect:** `recommendation.feasibility` and `unresolved_approvals` are never read, so a `conditional` ACT-10 goes Proposed, Approved, InProgress, Completed.
- **Reproduce:** `pytest tests/agents/test_evaluation_tools.py -rx` (strict xfail).
- **Required:** inside the same `BEGIN IMMEDIATE` transaction, refuse `approve`, `assign_owner` and `complete` unless the latest stored recommendation is `verified` with no unresolved approval. Resolving an approval must be its own recorded, role-checked event that produces a re-evaluated recommendation (`revalidate`), never free text, a model answer or a document. `actor_role` is currently caller-supplied: authenticated role evidence is needed before any claim of enforcement.
- **Note:** ACT-01, 02 and 04 to 09 are now returned as `conditional` with named prerequisites, so this gap covers ten actions, not one.
- **Accept when:** the xfail passes (then remove the marker), a verified control still completes, an infeasible one never leaves Proposed.

## 2. High: browser tests

- **Event loop:** `tests/e2e` leaves Playwright's session loop running, so later `asyncio.run` tests fail in one combined process. Scope the Playwright lifecycle to the e2e package or run e2e in its own process.
- **Navigation race:** `tests/e2e/test_real_data.py`, the last lines of `test_dashboard_on_the_published_snapshot_matches_independent_sql`: `count()` is read immediately after the click. Wait for either terminal state (`locator.or_(...).wait_for()`).
- **Accept when:** three consecutive clean runs, combined or in separate documented processes.

## 3. Adapter deadline

`ui/copilot.py` abandons the worker after 90 s without cancelling it. The backend now stops itself at `deadline_s` (default 75 s) and cancels generation and tool waits. No adapter change is required unless its timeout goes below 75 s; if it does, pass `deadline_s=timeout_s - 10` to `investigate`. Caller-initiated cancellation is still not supported.

## 4. Contract changes to render (no type changes)

- New `results` keys: `ranking`, `attribution_features`, and one per commercial tool (`forecast_demand`, `compare_dealers`, `simulate_scenario`, `find_trade_candidates`, `find_growth_opportunities`, `query_metrics`, `get_action_outcomes`).
- `attribution_features` is the SHAP chart source (base value and margin removed); `explain_prediction` keeps them for a totals display.
- Refusals: `route="abstain"`, `validation.passed=true`, answer starts `NOT ANSWERED.` Tool failure or deadline: the same with `passed=false`.
- After a model failure or failed validation, `recommendation` is null and no action text is present.
- Result rows carry `applicability` columns for growth lists; show them.
