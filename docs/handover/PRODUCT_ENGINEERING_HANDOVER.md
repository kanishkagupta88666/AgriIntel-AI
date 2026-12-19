# Product Engineering handover · 2026-12-16

> **Historical record.** The React application is on `main` and deployed on Azure. Current state: [final handover](FINAL_PROJECT_HANDOVER.md).

## Current handover · 17 December 2026

Start with [the integrated application](FINAL_DEMO.md). The isolated React workspace on `integrate/final-demo` now connects the pinned intelligence backend to approved v2 services, including authenticated simulated decisions and outcome review. [Session results](../sessions/2026-12-17_codex_integrate-final-demo_application.md) cover the ten journeys, browser and storage gates. Historical launch and status notes below describe their earlier branches. Independent verification remains pending.

## Earlier product checkpoints

The three workspaces support local analysis and a simulated decision lifecycle. The latest browser evidence uses invented records. A complete live investigation through recorded outcome remains unverified.

## Approved React and v2 preview · 2026-12-17

The owner approved React commit `1062dbc` as the visual baseline. The isolated preview serves the frozen `syn-interview-s42-v2.0-3a0ed2a85d` warehouse using Data runtime `5972952`, ML package `s42-v2-a3ef88e10f7e` and mart `marts-3a0ed2a85d-3dbd6594`. The [independent ML limitations](../ml/ML_READINESS_INDEPENDENT.md) apply. Production and the shared v1a.2 pointer stay outside the preview.

- [Launch](../../src/frontend/README.md) · [ADR](../architecture/adr/0004-react-product.md) · [Browser and integration evidence](../sessions/2026-12-17_codex_integrate-react-v2-preview_product.md).
- All enterprise rows and model outputs are synthetic. Pricing and financing estimates use assumptions. Public competitor analysis, live Copilot, supplier trade approvals, authenticated roles and a complete recommendation-to-outcome workflow remain pending.
- Keep the original Streamlit checkout, the four modified Product PNGs and the shutdown copies. The v2 screenshots are a separate capture set.

The remaining sections preserve the earlier product handover and its test results.

## React branch addendum · 2026-12-16

The owner authorized a parallel React implementation after the Streamlit checkpoint below. Start with [frontend/README](../../src/frontend/README.md), [ADR 0004](../architecture/adr/0004-react-product.md) and [verification](../sessions/2026-12-16_codex_feat-react-product.md). Branch feat/react-product starts at 4c21ee9, preserving PRs 16 and 17. The Mac screenshot variants in f95b3be remain separate. Keep them when reconciling.

P-01–04 and P-11 now have a React shell, dated reporting filters, dealer views, Plotly figures, Copilot conversation and queue. P-05–06 reuse C9 with an additional verified-only and consent gate in this adapter. Streamlit is unchanged. P-07–10 retain the earlier fallback and worker. React exposes current-scoped alerts and logged notifications. It does not install or dispatch jobs. New evidence covers isolated browser fixtures only.

Independent ML closure d25be7d supersedes earlier pending ML status for the reviewed pairing only. Product has an isolated preview adapter for syn-interview-s42-v2.0-3a0ed2a85d and s42-v2-a3ef88e10f7e. Verify it on the owner's prepared root before claiming live product integration. Expected shortfall orders risk provisionally. Projected shortfall is the USD estimate. The next gate remains consolidation with the lead. No activation, merger or live C7 claim.

## Resume here

Agent 3 owns Streamlit, charts, operational persistence and automation in `/workspace/AgriIntel-AI`, the only listed worktree. Preserve the review order below. No merge or model activation occurred. Retrieval, MCP and LangGraph remain paused under Agent 2.

| Checkpoint | Exact revision or artifact |
|---|---|
| Reviewed code and evidence | `design/connect-product` at `5d0b402ae8373a6e230f53591b465f4597a94805`, [open PR 17](https://github.com/kanishkagupta88666/AgriIntel-AI/pull/17) into the functional branch |
| Functional base | `feat/product-engineering` at `62badf938056407844cffa6cba4f9dfd4dfdf8b3`, [open PR 16](https://github.com/kanishkagupta88666/AgriIntel-AI/pull/16) into main |
| Remote main observed | `fe6cf4bfde290777f87c6fcfc21186872036dd76` includes services/predictions.py. The product checkout lacks that file and C4 prediction functions. Local origin/main is older at `613e7d742e9c0c31cf9811ee8d164d4af5eabf71`. |
| Original requirements | [README at fe777c4](https://github.com/kanishkagupta88666/AgriIntel-AI/blob/fe777c4c34ddbf6960396cd08ba03a4e68124321/README.md), current [README](../../README.md) §§4–6, 9–11, 15–22, 25–28, [spec](../project/PROJECT_SPEC.md), [plan](../project/IMPLEMENTATION_PLAN.md), [traceability](../architecture/TRACEABILITY.md), [interfaces](../architecture/INTERFACE_CONTRACTS.md). README governs. |
| Runtime | Python 3.12.14 in /tmp/product, Streamlit 1.68.0, Plotly 7.2.0. requirements.lock blob `b489e184861b9ec2146853730eb4faa80a649a97` |
| Git trees | ui `11294e2db97102c3a41b26ee60bf53e80f8f1570`, automation `b7f0f217b20f0566d0dde4968cc2acc226241939`, artifacts `0be18812889024e2548febfc663087ce8b78690f`, tests/e2e `cc4c8caaac73d9763ada2ab77d2c37bb73103435` |
| Data and model identity | Tracked manifests and validation reports for `syn-dev-s42-v1a.2-7ed5833cc9` and `syn-interview-s42-v1a.2-00e438b8bd`. These metadata files do not establish an active warehouse. Browser fixture `fixture-build-001`, cutoff 2026-10-31, playbook `fixture_v1`. No live risk, revenue, index or playbook version verified here. |

## Runtime and folder map

```text
app.py                         route one session across three workspaces
.streamlit/config.toml         theme defaults and minimal toolbar
ui/
  snapshot.py, health.py       read Gold pointer, manifests and freshness
  data.py, outlook.py          scoped C4 observations and provisional predictions
  pages.py, components.py      workspace composition, filters, review and export
  copilot.py                   C7 discovery, timeout, progress and stale checks
  charts.py, charts_extra.py   typed Plotly rendering and specialized charts
  theme.py, tokens.py          navigation, layout defaults and CSS variables
  product.css, fonts/          responsive regions and licensed local type
contracts/models.py            lead-owned scope, evidence, chart and decision types
database/paths.py              shared publication root
services/
  metrics.py                   Agent 1 read-only analytical interface
  ops_store.py                 Agent 3 transactional SQLite ledger
automation/
  schedule.py                  host-invoked worker, lock and run log
  alerts.py, briefing.py       detection, delivery reservations and summaries
artifacts/                     versioned manifests and validation reports
tests/
  ui/                          component, app, SQL, chart, ledger and worker tests
  services/, contracts/        fixtures and shared boundary checks
  e2e/                         real Streamlit subprocess, Chromium and isolated provider
docs/
  screenshots/                 historical, design and Connect browser evidence
  sessions/, handover/         chronological evidence and current restart guide
```

Read `$AGRIINTEL_DATA_ROOT/gold/active.json` (C2) and scope (C3). Dashboard calls C4 directly so an LLM outage leaves published observations available. The UI caches up to 64 results keyed by function, scope and build and rejects mismatched builds. C7 supplies typed investigation results from Agent 2's C5 MCP and C6 retrieval workflow. C8 renders returned data. C9 writes only operational state under `ops/ops.sqlite`. C10 supplies versioned actions. Preserve immutable Gold and separate writable operations. No Bronze, Silver, Gold partition or temporal split changes.

**Design rationale.** [Measured Connect comparison](../architecture/UI_DESIGN_SYSTEM.md#connect-shell-review) explains the 54px viewport header, 230/52px rails, ten destinations, horizontal filters, compact KPIs and locally loaded OFL Roboto. The inset masthead and filter sidebar consumed navigation space. Keyed Streamlit containers retained Python contracts and native keyboard controls. React would require an API and repeat state and audit validation. Revisit only with owner approval if canvas tables, drawer behavior or rerun focus become unacceptable. Plotly shares interactive and exported figures. SQLite isolates transactional writes from read-only DuckDB. A separate host worker avoids one scheduler per browser session.

## Evidence and acceptance

[Latest execution report](../sessions/2026-12-15_codex_design-connect-product_shell.md) and retained pytest output agree on **150 passed, 2 skipped in 94.56s** for `python -m pytest tests/ui tests/e2e tests/contracts tests/services -q --tb=short -rs` with system Chromium. Skips were tests/ui/test_data.py:69 and tests/e2e/test_real_data.py:28 because no snapshot was published. This consolidation reviewed those results without rerunning screenshot writers. No independent production sign-off.

- [23 captures](../screenshots/connect/after/) at tree `364e4cd7d151fb8a311dfd8cdd1730586ef1311d`. [Dashboard](../screenshots/connect/after/1440.png), [dealer](../screenshots/connect/after/dealer.png), [Copilot stand-in](../screenshots/connect/after/02_copilot_answer_fixture.png), [approval](../screenshots/connect/after/03_decision_saved_fixture.png), [phone chart](../screenshots/connect/after/mobile_chart.png), [health](../screenshots/connect/after/health.png).
- Chromium passed five sizes, 1920×1080, 1440×900, 1280×800, 1024×768 and 390×844. Verified header bounds, rail toggle, fonts, keyboard activation, overflow, month range, routes, hover, CSV, errors and restart. [Previous design](../screenshots/design/after/) is a separate baseline.
- [Earlier session](../sessions/2026-12-15_agent3_feat-product-engineering_session2-live-app.md) reports independent SQL comparison on the interview build. [Earlier published dashboard](../screenshots/10_command_center_published_snapshot.png) predates the redesign. Only fixture metrics were independently recomputed in the latest run. Browser tests exercise a real UI with a deterministic provider. They establish neither live AI quality nor external delivery.

## Requirements register

Each row separates code evidence from the evaluation actually available. Test names without paths refer to tests/ui. Passed means the cited local coverage passed in the recorded suite. Partial means part of the original requirement remains open.

| ID and original requirement | Actual implementation | Supporting evidence | Evaluation | Status | Limitation | Dependency | Next action |
|---|---|---|---|---|---|---|---|
| P-01 Command Center without LLM | Separate retail, wholesale, targets, attainment, below-plan counts, three completed months and up to three priorities | ui/data.py, pages.py | test_app_live.py and test_data.py independent fixture SQL passed | Partial | Lowest attainment is not impact ranking. Missing matched peers, quarter view, global period and HP controls | Agent 1 metrics and scoring | Reconcile one publication and test common scope across views |
| P-01 Dealer risk and demand | Forecasts tab requests ranking, risk detail, point shortfall, 80% interval and SHAP over next three complete months | ui/outlook.py | test_outlook.py interval and reconciliation passed | Blocked live | No model validation here. Point gap differs from expected scenario loss | Reviewed C4, model IDs, CRM leakage and macro release-date clearance | Verify clean imports and reconcile prediction IDs on matching build before display |
| P-01 Inventory redistribution | Aging, trailing demand and inventory detail | ui/data.py, pages.py | Fixture inventory and chart tests passed | Partial | No constrained transfers, cost, compatibility or forward supply proof | Agent 1 optimizer, playbook | Validate unit conservation and eligibility before proposals |
| P-01/P-04 Replacement, precision cross-sell, aftermarket, win-back | Growth availability message and generic proposal UI | ui/pages.py | Growth route passed. No opportunity evaluation | Blocked | No verified customer ranking or deduplicated opportunity values | Fleet, service, compatibility, consent and calibrated scores or labelled rules | Check each signal separately and abstain on missing compatibility |
| P-01/P-03 Agricultural market risk, geography and research | Territory heatmap and dated-evidence question handoff | territory_comparison, market route | Route passed. No live cited answer | Partial | No county demand proxy, market share inference or validated competitive signal | Agent 1 dated indicators and Agent 2 indexed sources | Test as-of citations and geography coverage |
| P-02 Eight chart types | Actual/target line with separate forecast comparison, ranked bars, inventory scatter, territory heatmap, CRM funnel, SHAP, shortfall waterfall and before/after | ui/charts.py, charts_extra.py | test_charts.py, test_charts_extra.py and range/hover browser checks passed | Renderers verified locally | Generic ChartSpec supports line, bar and scatter. Funnel has no stage feed. Specialized charts need typed results | Lead contracts and C4 | Validate stage counts, grain, units and all live chart routes |
| P-03 AI Copilot and next-best action | Shared dealer scope, suggestions, session history, progress, summary, charts, citations, trace, fallback, retry and submission guard | ui/copilot.py, components.py, tests/e2e/fixture_entry.py | test_copilot_runner.py and fixture workflow passed | Partial | No durable saved investigation, complete incident/prediction handoff or verified live MCP trace. 90s timeout can leave work running | Agent 2 investigate(), C5–C7 and C10 | After release from pause, trace one real incident through tool evidence, validation and abstention |
| P-04 Decision and Impact Center | Proposal queue, state counts, owner, replay, impact, feedback and alerts | ui/pages.py, components.py | Browser approval, impact tab and restart passed | Partial | No complete value-ranked playbook comparison or pricing/financing scenario controls | Scenario service, versioned action checks | Compare conditional margin and cost without claiming uplift |
| P-05 Human control | Append-only approve, reject, modify, defer, reassess, assign, cancel, simulate completion and close | services/ops_store.py, review_panel | test_ops_store.py passed late retry, concurrent IDs and edit lock across deferral | Partial | Edited proposals require fresh verification. Unedited conditional proposals are not categorically blocked. No authenticated role or consent proof | Trusted evaluate_action and owner policy | Require evidence of all mandatory checks before live eligibility and test unresolved conditions |
| P-06 Outcomes and controlled feedback | Baseline, follow-up, horizon, measured change, closure guard and pending feedback | OpsStore.record_outcome and record_feedback | Store persistence and idempotency passed | Partial | Manual observations, no causal estimate, incomplete cost, censoring, comparison and feedback adjudication | Mature observations and reviewers | Distinguish missing, pending and censored outcomes. Review reasons before ranking changes |
| P-07 Historical replay | Earlier dealer observations and UTC ledger cutoff | pages.monitoring, OpsStore.replay | Browser replay and hidden immature/late records passed | Partial | No independent historical inference replay | Agent 1 historical snapshots | Verify each cutoff against data available then |
| P-08 Morning briefing | Hourly entry point, lock, run log and daily atomic local brief | automation/schedule.py, briefing.py | test_automation.py daily guard, lock and sanitized failure passed | Partial | No installed host job, verified warm-up or top-three graph investigation | Host schedule, C4 and C7 | Dry-run freshness and fallback under approved cadence |
| P-09 Alert history | Observed attainment below assumed 80% and 50%, dedup by build/dealer/severity, escalation and measured recovery | automation/alerts.py | Duplicate, escalation and recovery tests passed | Partial | Missing targets cannot resolve incidents. No complete seasonal, inventory or forecast monitoring | Approved thresholds and fresh builds | Test stable incidents across publications |
| P-10 Slack | Explicit opt-in and webhook, reserve delivery before network I/O | automation/README.md, alerts.py | Transport doubles passed. No live send | Blocked live | Crash after reservation can lose delivery | Authorized test channel and retry policy | Reconcile uncertain sends before any retry |
| P-11 Export | Build-stamped CSV, interactive Plotly HTML and briefing text | components.export_buttons | Chromium CSV content passed. HTML generation exercised | Partial | HTML needs CDN. Source CSV retains full series. Offline and disclosure coverage unverified | Export policy and remaining tool results | Check scope, provenance and offline behavior per renderer |
| O-01–03 Deployment, CI, recovery | Local health, stale and storage states, retry and documented SQLite recovery | ui/health.py, automation/README.md | Empty state, backend error and process restart passed | Partial | No hosted restore drill, CI sign-off or authenticated deployment here | Lead infrastructure, backup and durable storage | Verify restore, integrity check, publication rollback and ledger before scheduling |
| O-04 and §22 Performance and access | Cached observations, keyboard controls, text status, responsive charts and table fallback | ui/pages.py, tests/e2e/test_design.py | Five viewport cases passed. No latency benchmark | Partial | No screen-reader, native phone, memory or cache-hit study | Representative publication and target hardware | Measure cold/warm p50/p95, common p95 under 10s, warm p95 under 1s and warm dashboard under 3s |
| O-07/O-08 Intervention comparison and reviewed ranking | Outcome and feedback storage only | services/ops_store.py | Pending feedback persistence passed. No comparative evaluation | Missing downstream | No no-action simulator or reviewed ranking update | Agent 1 evaluation and owner approval | Define comparator, review decisions and test versioned changes offline |
| §§6, 22, 27 Closed loop | Fixture dealer to simulated approval, separate outcome tests | tests/e2e/test_workflow.py and test_ops_store.py | Local flow passed. No complete live run | Blocked | No independent proof across all services | Lead gate, Agent 1 and Agent 2 | Reconcile evidence, IDs, decision and mature outcome on one approved build |

## Decisions and safe restart

1. Owner and lead decide review order for the stacked PRs, acceptance of the Connect design against the five missing references, and permission to use a supplied corporate logo. Independent disclosure stays visible.
2. Owner sets approval roles, consent, conditional-action policy, outcome windows, monitoring thresholds, time zone, retention, Slack test authorization and deployment budget. No commercial writes or automatic retraining.
3. First technical check after authorization is a read-only reconciliation of the approved publication, imports and manifests. Keep AGRIINTEL_INVESTIGATE_ENTRY unset outside tests. Start locally with `python -m streamlit run app.py` only when ready. Compare independent SQL before connecting the investigation service. Leave worker and Slack disabled until their separate checks. Tableau and cloud remain supplemental after core acceptance.

### Private demonstration addendum · 17 December 2026

Resume on feat/product-demo, based on integrate/react-v2-preview at 2fd1a3e. Keep historical screenshots and the Streamlit fallback intact. [Runbook](../../deploy/README.md) · [Browser evidence and open integration checks](../sessions/2026-12-17_product-demo.md). The local sample and protected container are separate from the approved analytical runtime. Next verify the isolated R, D and A combination before demonstrating any real investigations. No shared activation, deployment or Slack delivery occurred.
