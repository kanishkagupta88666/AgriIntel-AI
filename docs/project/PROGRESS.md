# Progress

## 19 December 2026 · Project closed

The application is deployed, merged into `main` and handed over. Start with the [final engineering handover](../handover/FINAL_PROJECT_HANDOVER.md).

- **Live:** revision `agriintel--0000007` (r5) is healthy. Nothing was redeployed.
- **Slack:** the first scheduled briefing was delivered on 18 December at 14:00:47 UTC. This closes the open item in the entry below.
- **Tests on the `src/` layout with approved data:** 825 passed, 15 skipped, 1 failed. The failure is an outdated opt-in browser test.
- **Restore:** rehearsed from fresh clones on the same Mac.
- **Still open:** independent retest of the RAG and agent corrections, the 50- and 136-question benchmarks, human-reviewed answers, dependency updates, and an off-machine copy of the private artifacts.

[Closure session](../sessions/2026-12-19_claude_docs-final-closure_project-closure.md)

## 18 December 2026 · Hosted demo ready for personal review

[Open AgriIntel AI](https://agriintel.calmsky-2767d913.northcentralus.azurecontainerapps.io). Revision `agriintel--0000007` runs r5 on Azure. The [release report](../sessions/2026-12-18_codex_integrate-final-demo_release.md) records hosted latency, cancellation, two investigations, recommendation review, session isolation and test results. The first scheduled Slack delivery remains unconfirmed. Data are synthetic, forecasts provisional and decisions simulated. No shared publication changed.

## Earlier checkpoints

## 2026-12-18 · Azure preparation, not deployed

The unchanged approved image now runs with a [mounted hosted wrapper](../../deploy/integrated/README.md#check-the-hosted-additions). In an offline container check a completed decision survived container replacement and one allowlisted alert reached a fake Slack transport exactly once. Two Azure templates compile. The portal shows an allowed region and unused registry and storage allowances. Gemini tier, native Azure startup and real Slack delivery are unverified. [Evidence](../sessions/2026-12-18_claude_integrate-final-demo_azure-preparation.md). Next: owner approval.

## 2026-12-18 · Linux amd64 packaging

The [integrated container](../../deploy/integrated/README.md) ran on Docker Desktop with networking disabled, the isolated v2 bundle, offline retrieval, all 15 MCP tools registered and a disposable simulated ledger. [Focused results and release boundaries](../sessions/2026-12-18_codex_integrate-final-demo_linux-amd64.md). No Azure resource changes, uploads, model activation or independent approval. Confirm region, access, costs and ephemeral storage before release review.

## 2026-12-17 · Final demo integration

The integration branch connects the approved React product to isolated v2 analytics and the pinned P0.4 remediation graph. All ten local demonstration journeys produced the expected route, including one refusal. Real MCP calls reached the product, manager and finance credentials were enforced and a disposable ledger exercised simulated decisions through outcome review and feedback. The operating demo has its own ledger.

The next gate is consolidated independent verification against the frozen questions, labels and safety criteria. Live model and judge calls, external Slack, a protected remote sample, production identity and activation remain outside this checkpoint. [Launch and boundaries](../handover/FINAL_DEMO.md) · [Session evidence](../sessions/2026-12-17_codex_integrate-final-demo_application.md). Earlier status entries describe their own checkpoints.

**P0.3 · 16 December 2026 · APPROVED FOR RAG AND MCP INTEGRATION — SUBJECT TO DOCUMENTED CAPABILITY LIMITATIONS.** [Independent decision](../ml/ML_READINESS_INDEPENDENT.md) · [Verification and isolated preview](../sessions/2026-12-16_independent-ml-closure.md). Runtime 5972952 with s42-v2-a3ef88e10f7e only. Shared 1a.2 remains active. No production or activation approval. Earlier entries are historical.

## 2026-12-16 · Data and ML workstream consolidation

The implementation branch now verifies existing mart identity, manifest, database, schema and counts before reuse. It rejects invalid or nonfinite scenario changes before calculation. The unmodified 7721325 probe exited 0 with the corrected implementation. Implementation evidence includes 25 focused passes, 347 full-suite passes with four public-file skips and seven passes during isolated rollback rehearsal. The three existing interview packages passed strict checks and reconciliation. The integration suite separately passed 268 tests with four skips in 32.37 s. Both environments passed dependency checks for 140 packages. No model refit or data refresh for the sealed candidate.

Read the branch handover with `git show ac5770c:docs/handover/CONTEXT.md`. The same directory contains DATA_ENGINEERING_HANDOVER.md and ML_ENGINEERING_HANDOVER.md. See `git show ac5770c:docs/sessions/2026-12-16_data_ml_consolidation.md` for commands and provenance. The feature register retains all 72 original rows, including both legacy DQ-17 descriptions.

The subsequent R5 review closed these two findings. No downstream work was started.

Blueprint v1 prepared. No code, data, models, or environment have been validated yet. Next gate: Phase 0 + Phase 1A (bootstrap and dev-scale synthetic simulator). Public data acquisition follows separately. Record actual commands, tests, data counts, assumptions and blockers here.

## 2026-12-13 — Engineering configuration (integration lead, main)
Configuration only. **P0.1 is not started, and no application feature is complete on `main`.** Details: `docs/sessions/2026-12-13_integration-lead_main_config-sync.md`.

- **Shared configuration:** a canonical `.gitignore`, `.claude/settings.json` and the CLAUDE.md documentation protocol are committed byte-identically on `main`, `feat/data-engineering`, `feat/ml-validation` and `feat/agentic-rag`.
- **Verification:**
  - Ignore test matrix: 69 must-ignore and 31 must-track paths, 0 failures in each worktree.
  - No tracked secrets or large generated files were found.
- **Tooling:**
  - pyright 1.1.414: the language-server handshake was verified.
  - uv and uvx 0.13.15.
  - GitHub work goes through the `gh` CLI; the GitHub MCP server is disabled.
- **Branch status as recorded in Git; not re-verified by the integration lead:**
  - `feat/data-engineering` f8205fb: Phase 1A seeded synthetic generator.
  - `feat/ml-validation` d0436eb: independent validation framework and ML methodology.
  - `feat/agentic-rag` 5fc2f8d: public market data and RAG source corpus.
  - None are merged.
- **Blockers:**
  - `README.md` (the comprehensive v2.0 specification) is absent on every branch.
  - The specs are still labelled v1.0 baseline.

## 2026-12-13 — P0.1 audit (integration lead, main)
**P0.1 is complete and awaits approval of the launch plan. P0.2 has not started.** Details: `docs/sessions/2026-12-13_integration-lead_main_p0.1-audit.md`.

- **Specification:** README v2.0 (28 sections) is committed, which clears the two blockers above. The other specs are aligned to it.
- **GitHub:** access works and the repository is private. The remote holds only `main` at 1aed809. Local `main` is ahead, and no feature branch has been pushed.
- **Tests:** 93 of 93 passed (Data 11, ML 77, RAG 5).
- **Data:** the dev dataset has 274,500 rows in 19 tables and reproduces exactly. The interview dataset has never been generated.
- **Main finding:** the independent validator rejects the dev dataset (4 failed checks from 2 causes).
- **Not built on any branch:** warehouse, metrics, models, search index, MCP, LangGraph, dashboard, decisions, monitoring, Slack.

**Open blockers**
1. Approval of contract rulings C0.1 to C0.5 (`docs/architecture/INTERFACE_CONTRACTS.md`).
2. `libomp` is not installed, so XGBoost can't run.
3. No Gemini API key, so there are no live LLM answers.
4. No off-machine copy of any feature branch until the push is approved.

## 2026-12-13 — Integration launch (integration lead, main)
**P0.1 is approved. Four pull requests await review; nothing is merged and no agent has started.** Details: `docs/sessions/2026-12-13_integration-lead_main_integration-launch.md`.

- **Blockers cleared from the list above:** rulings C0.1 to C0.5 decided; `libomp` installed and XGBoost runs; Gemini access verified with one live call; feature branches pushed.
- **Data contract:** the validator accepts historical receipts (C0.1). The dev dataset now fails 1 check, not 4. It is **still not validated**.
- **Shared baseline:** one dependency set with a hashed lock file, typed contracts, and the `agriintel-gate` skill.
- **Tests:** contracts 18, Data 12 plus 1 expected failure, ML 87, RAG 6. Merge rehearsal in a clean clone: no conflicts, 119 passed, 4 skipped, 1 expected failure.

**Open**
1. Review and merge the pull requests, then create `AgriIntel-Product` and launch the agents.
2. Engine-hours defect (C0.2), Agent 1's first task. Warehouse publication waits for it.
3. The single live Gemini call took 21.9 s. Agent 2 measures latency properly.

## 2026-12-13 — Integrated baseline (integration lead, main)
**Pull requests #1 to #4 are merged (`d205161`). The baseline is for development only: it is not validated or release-ready.** Details: `docs/sessions/2026-12-13_integration-lead_main_integrated-baseline.md`.

- **Merge commits:** #1 `22cef18`, #2 `03ebdf8`, #3 `5ddf41f`, #4 `d205161`. No branch was deleted or rewritten.
- **Tests on `main`:** 119 passed, 4 skipped, 1 expected failure (engine hours). Where the downloaded files exist: 123 passed, 0 skipped, 1 expected failure.
- **Rulings C0.1 to C0.5 approved.** C0.3 adds time-at-dealer and realistic transfers; C0.4 ties targets to the forecast horizon.
- **Validator:** the checks for those clarifications are in PR #6, awaiting review. With them, the dev dataset fails 4 checks.
- **Scope:** all of README v2.0 is mandatory. `docs/architecture/TRACEABILITY.md` tracks it.

**Open**
1. Agent 1: make the dev dataset pass, then the warehouse and metric service.
2. Review PR #6.
3. Project lead input needed later: Slack test workspace and webhook; hosting provider and budget.

## 2026-12-15 — Validator approval (integration lead, main)
**PR #6 is merged (`581099f`). The dataset is not validated, and no agent session has run yet.** Details: `docs/sessions/2026-12-15_integration-lead_main_validator-approval.md`.

- **Validator:** checks the four approved requirements: engine hours, the 25% same-day transfer limit, time at the current dealer, and targets through January 2027. 106 tests pass.
- **Settings:** only the validator's operator can change the 25% limit, and a manifest can't shrink the forecast horizon.
- **Tests:** 138 passed, 4 skipped, 1 expected failure on `main`; 142 passed, 0 skipped, 1 expected failure in `AgriIntel-RAG`.
- **Dev dataset:** 184 checks pass and **4 fail**.

**Open**
1. Agent 1: fix the generator and pass on several seeds. The lead then removes the engine-hours `xfail`.
2. Project lead input needed later: Slack test workspace and webhook; hosting provider and budget.

## 2026-12-15 — Generator fix integrated (integration lead, main)
**The dev dataset passes independent validation.** Agent 1's verified commit `9b210b0` is merged; its later commits are not yet reviewed. Details: `docs/sessions/2026-12-15_integration-lead_main_generator-fix-integration.md`.

- **Verification:** regenerated seeds 42, 7 and 2026 myself; the unchanged validator exits 0 on each (189 pass, 0 fail, 2 skip). Seed 42 is byte-identical to the agent's build.
- **Direct counts:** 0 engine-hour decreases, 0 same-day transfer sales, exact time at dealer, age from original receipt, January 2027 targets for every pair.
- **Engine-hours `xfail` marker removed** after reproducing the pass. Tests: 148 passed, 4 skipped; 152 passed with the downloaded files.
- **`.gitignore`** now covers `data/index/`, `data/models/` and `data/ops/`.
- **Under review, not merged:** Agent 2 retrieval (real-corpus tests fail in checkouts without the documents); Agent 3 chart engine, decision store (modify-then-approve skips the feasibility recheck) and app shell.

## 2026-12-15 — Snapshot publisher integrated (integration lead, main)
- Agent 1's `87f35ae` merged. The published dev snapshot equals the lead's independent seed-42 build in every row of all 19 tables. It flags the 321 historical receipts ($64.3M), gives $1,446.3M in-period wholesale, and refuses writes.
- Tests: 154 passed, 4 skipped; 158 passed with the downloaded files.
- **Open, lead:** `active.json` keeps `index_id` null although Agent 2 has published `idx_d0a3b968a3e3`. Only Agent 1 writes `gold/`, so the contract needs a way to record it. The manifest also records "validated_by" without the validator's commit.

## 2026-12-15 — Metric service integrated (integration lead, main)
- Agent 1's `208e06e` merged: `get_sales_metrics`, `get_dealer_performance`, `get_inventory_health`, with Agent 1's session report.
- Lead's independent SQL on the published snapshot gives the same total retail ($1,671,351,206.60), total wholesale ($1,446,324,363.21), Q3 2026 attainment (110.42%), all 20 dealers' revenue and targets, 245 units on hand and 44 aged over 180 days.
- **Latent issue (minor):** a period with targets for only some of its months would compute attainment against the partial target instead of returning null. No such gaps exist in this build (0 missing dealer-family-months).
- Tests: 171 passed, 4 skipped; 175 passed with the downloaded files. Agents 2 and 3 can now use the metric service.

## 2026-12-15 — Reviews pending merge (integration lead)
- **Agent 2:** retrieval evaluation reproduced exactly. The MCP server and workflow were verified live: the default `gemini-3.8-flash` times out and is labelled as fallback; `gemini-3.6-flash` answers in 11.5 s with a validated citation. **Not mergeable** until its 18 document-dependent tests skip cleanly where the documents are absent.
- **Agent 3:** app shell verified in a browser. **Not mergeable** until the decision store requires a feasibility recheck after a modification.
- **Decision for the project lead:** keep `gemini-3.8-flash` as the default, or switch to `gemini-3.6-flash` while 3.8 is unavailable.

## 2026-12-15 — Data-quality and answerability audit (integration lead, `docs/data-quality-audit`)
**Initial audit done; no generator, validator threshold or agent file changed.** Details: `docs/sessions/2026-12-15_integration-lead_docs-data-quality-audit_dataset-quality.md`.

- **Validation:** the unchanged validator passes dev seeds 42, 7 and 2026 and an interview seed-42 build the lead generated in scratch (1,717,914 rows, 13.75 MB, 8.6 s, 790 MB peak; 189 pass, 0 fail). The interview build is **not published**.
- **Missingness:** no unplanned nulls, empty strings, duplicate keys or orphans; every null is a documented state. Missing-data policies defined per field.
- **Realism:** demand and targets are stochastic; engine hours, service frequency, replacement, PTx uptake and financing are deterministic or not driven by the factors the capabilities need.
- **Target-miss shift** (train 70–82%, test 45–57%) is caused by the scripted macro path and the backward-looking target rule; it persists on every build. Not to be tuned away.
- **Public data:** 96% of market rows lack release dates; no Deere or CNH documents; undated documents stay retrievable at every as-of date on the RAG branch.
- **Coverage:** 136 questions: 66 data-ready, 33 ready with a limitation, 21 blocked by data gaps, 16 must abstain. None answerable in the app yet.
- **Tests:** 174 passed, 4 skipped after rebasing on `main` at `99461f8` (3 new audit tests).

**Open**
1. Hand the extension tasks to each agent at its next session boundary (launch plan).
2. Lead: G-10 macro truncation, G-16 evidence-state contract, V-01 to V-03.
3. Decide G-21 (growth-opportunity MCP tool) in an ADR.

## 2026-12-15 — Data-quality remediation (integration lead, `docs/data-quality-audit`, PR #13)
**Approved audit pushed as PR #13; lead remediation added to it. Nothing merged by this session.** Details: `docs/sessions/2026-12-15_integration-lead_docs-data-quality-audit_remediation.md`.

- **G-10 fixed:** future synthetic macro values cannot enter historical features; every table has an availability rule. No model or feature reads the macro table yet.
- **G-22 found and fixed:** the validator never loaded upgrades or the macro table. Now 208 checks; all six builds pass.
- **Interview scale:** seeds 42, 7 and 2026 validated (208/0) and reconciled (wholesale split, units, ledger, snapshots, ownership). After `main` merged PR #14, the published warehouse was compared read-only with the lead's seed-42 build: equal in all 19 tables (representation differences only). Published models use no macro or market feature.
- **G-16 contract:** missing, scenario and stale states; existing evidence IDs unchanged; Product and RAG branch tests unchanged with it.
- **ADR 0004** resolves G-21. **Scenario S3** run: passes; found G-23 (supply setting delays rather than limits supply). Seven scenarios blocked, with owners.
- **Tests:** 203 passed, 4 skipped.

**Open**
1. Review and merge PR #13 (coordinate with the other lead session's merges).
2. Hand tasks A1-DQ1 to A3-DQ3 to the agents at their next session boundary.
3. Project lead: FRED and NASS API keys if Agent 2 needs them for release dates and regional series.

## 2026-12-15 — Interview snapshot integrated (integration lead, main)
- Agent 1's `79c860c` merged. `active.json` now points to `syn-interview-s42-v1a.2-00e438b8bd`: 1,717,914 rows, 120 dealers, 15,000 customers, 29.6 MB.
- **Lead verification:** regenerated interview seeds 42, 7 and 2026, each in about 6 s with about 840 MB peak memory. The unchanged validator exits 0 on each (189 pass, 0 fail, 2 skip), and the published warehouse equals the seed-42 rebuild in every row.
- **Direct counts:** 0 engine-hour decreases; 3,617 transfers, 2,707 sold after transfer, 0 the same day; ages exact; 702 of 702 January 2027 targets.
- **Totals:** 1,961 historical receipts ($379,981,686.92) excluded; in-period wholesale $8,906,719,574.95; retail $10,330,159,836.05 over 44,186 sales. The metric service gives the same totals.
- Tests: 171 passed, 4 skipped.

## 2026-12-15 — Risk and revenue models integrated (integration lead, main)
- Agent 1's `e0deda4` merged: point-in-time features, logistic risk model (chosen over XGBoost on validation), XGBoost dealer revenue forecast, SHAP explanations, `predict_dealer_risk`, `rank_risks`, `explain_prediction`. Both models are published, and `active.json` names them.
- **Lead verification:**
  - Test PR-AUC 0.816 and ROC-AUC 0.843 reproduced from labels computed independently in SQL (960 rows, 45.2% prevalence).
  - Features unchanged after truncating every table at three origins.
  - All 5,280 rows are in the split the validator expects.
  - Logistic attributions add up (9e-15).
  - Projected shortfall = max(target − forecast, 0) on every ranked row.
- **Upper bound:** the generator's CRM pipeline foresees 63% of next-quarter sales (I-07). The risk score is not evidence of real forecasting skill.
- **Defect (Agent 1):** `import services.predictions` on its own fails with a circular import; importing `services.metrics` first works.
- **Fixed (lead):** the leakage split check false-failed correct frames under pandas 3 (T-14).
- Tests: 204 passed, 4 skipped.

## 2026-12-15 — PR #13 brought up to date with main (integration lead)
- Merged `main` at `613e7d7` into `docs/data-quality-audit` (no history rewritten). Documentation conflicts were resolved keeping both sides; this branch's insight IDs were renumbered (I-08 to I-13, T-16 to T-21) because PR #15 had used I-07, T-14 and T-15.
- **Tests:** 236 passed, 4 skipped (public data absent in this worktree). Against the RAG worktree's downloaded data: 4 market tests pass; the document-count test fails (27 documents, test allows 15 to 25). That is open on Agent 2's branch.
- Validator 208/0 and reconciliation pass on the active snapshot's build. Report: `docs/sessions/2026-12-15_integration-lead_docs-data-quality-audit_pr13-merge-review.md`.

## 2026-12-15 — Independent generator 1a.4 readiness gate (integration lead)
**Publication decision: not approved.** Candidate commit `532f7fd` is structurally reproducible but does not satisfy the mandatory data-readiness gaps.

- Clean worktree: 242 tests passed, 4 skipped.
- Three independent interview builds pass 208 validator checks with 0 failures and reconcile successfully.
- Seed 42: 2,061,960 rows, 15.759 MB; seed 7: 2,088,600 rows, 15.742 MB; seed 2026: 2,068,191 rows, 15.764 MB.
- Independent temporal suites: 48 passed; targeted audit/reconciliation suite: 21 passed.
- Robustness dev builds S1, S2, S3 and S8 pass structural validator and reconciliation checks.
- Remaining blockers: G-01, G-03, G-04, G-06, G-07, G-09, G-15, G-17 and G-23; CRM expected-close revisions and quoted/purchased product remain missing.

## 2026-12-16 — Schema v2 handoff (integration lead)
**Status:** implemented and pushed on a feature integration branch for Claude data-generator remediation.

- Added optional v2 tables and compatibility fields for G-01, G-05, G-06, G-09, G-15 and G-17.
- Existing v1 snapshots remain readable; present extension data is validated independently.
- Temporal truncation classifies and bounds every new dated table.
- Added typed chart, provenance, index publication and governed-query contracts.
- Established a versioned independent 50-question benchmark and private release verification mechanism.
- No bulk dataset, generated 1a.4 artifact or snapshot was uploaded or activated.
- Targeted contract suite: 82 passed.

## 2026-12-16 — Final schema reconciliation and strict readiness (integration lead)
- PR #19: reviewed against `main`, mergeable; exact Claude handoff posted. Commit `e06ee42` adds strict v2 readiness and private-release download verification.
- PR #18: conflict reconciliation pushed at `029d123`; `CHANGELOG.md` and `docs/project/PROGRESS.md` preserve both sides. Reconciled checkout: 236 passed, 4 skipped.
- PR #16 and PR #17: coordinated independently; PR #16 remains the functional product checkpoint and PR #17 remains the separate visual redesign.
- Strict v2/release tests: 36 passed; full suite: 254 passed, 4 skipped; 140 dependencies compatible.
- PR #19 and PR #18 require authorized external merge approval. No merge was performed by this session.
- Claude 1a.5 commit `186cbe9` is delivered on the data branch, but its readiness report remains explicitly 1a.4/not approved and no final candidate bundle was verified by the independent gate. Publication stays blocked.

## 2026-12-16 — Independent generator 2.0 final data gate (integration lead)
**Decision: APPROVED FOR ML DEVELOPMENT.** This is data-level approval only.

- Candidate commit `ac4a02a`; seeds 42, 7 and 2026 packages pass independent package checksums.
- Strict v2 validator: 312 pass, 0 fail, 0 warn, 2 optional public-data skips per seed.
- Independent reconciliation passes all three seeds.
- Seed-42 temporal integrity passes feature invariance and every event-history rule.
- Nullable integer handling accepts nulls and whole-valued floats, rejects fractional terms.
- Candidate remains inactive and unpublished.
- Downstream blockers: S5 consumer handling, S7 ML remediation, public vintages/regional sources, county geography, benchmark G-08, outcome store G-18 and RAG integration.

## 2026-12-16 — P0.3 independent implementation review (integration lead)
**ML Readiness Gate: NOT APPROVED.**

- P0.3 commits `7416517` and `8f46391` are present on `feat/data-engineering`.
- P0.3 branch test suite: 312 passed, 4 skipped.
- Integration suite: 267 passed, 4 skipped.
- Existing evidence covers core risk/revenue/demand, ranking, opportunities and cache, but no ML approval is inferred from aggregate accuracy.
- Product-launch defect: 33,082 / 33,153 / 33,395 units manufactured before launch across seeds 42 / 7 / 2026; 31,384 / 31,453 / 31,680 owned-before-launch. P0.3 filters owned units; additional quoted-pipeline safeguards and a data-repair decision remain.
- Artifact-integrity implementation and negative/tamper tests are prepared; Claude must coordinate a revised package format without rewriting original candidate provenance.
- S5, S7, public vintages and the independent RAG stage remain open.

## 2026-12-15 · Connect shell on design/connect-product

The design branch now uses full-width navigation, scoped dealer history and tabbed decision evidence. The [visual review](../architecture/UI_DESIGN_SYSTEM.md#connect-shell-review) distinguishes public reference measurements from design choices. The previous design images and functional PR #16 remain available. Commercial figures in new browser captures are invented for isolated tests. Published readiness, official logo permission and exact reference approval remain open.

## 2026-12-17 · Approved React product and v2 analytical preview

The user approved `1062dbc` as the Product visual baseline. The integration checkpoint reuses `5972952`, `s42-v2-a3ef88e10f7e` and `marts-3a0ed2a85d-3dbd6594` with the frozen seed-42 v2 warehouse. Preview data and writes are isolated. See the [Product handover](../handover/PRODUCT_ENGINEERING_HANDOVER.md) for browser evidence and the remaining workstream dependencies.
