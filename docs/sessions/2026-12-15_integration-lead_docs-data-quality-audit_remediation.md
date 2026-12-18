# Session report: data-quality audit approval and lead remediation

| Field | Value |
|---|---|
| Session ID | 2026-12-15-data-quality-remediation |
| Date | 2026-12-15 |
| Agent | Claude Code (Opus 5.5), integration lead |
| Branch | `docs/data-quality-audit` (worktree `AgriIntel-DQ`), PR #13 |
| Type | Rebase, push, PR, validation and contract fixes, ADR, documentation |

## Objective
Push the approved audit as a pull request, then do the integration lead's share of the remediation: temporal leakage (G-10), interview-scale verification, the evidence-state contract (G-16), the query-coverage ADR (G-21), runnable robustness scenarios and concrete tasks for the agents. No agent worktree was modified. No merge was made.

## Coordination
- `main` had moved to `99461f8` (PRs #10 to #12 from the other lead session). The unpushed audit commit was rebased onto it. Three conflicts (README, PROGRESS, CHANGELOG) were resolved by keeping every line from `main` and adding the audit's lines.
- Agent branches were read only through `git archive` exports in the scratch folder.

## Changes
| File | Change |
|---|---|
| `validation/leakage.py` | Availability rules: macro month visible after month end and never after history end; `TEMPORAL_CLASS`; `STATIC_TABLES`; `check_tables_classified`; `truncate()` refuses unclassified tables |
| `validation/schema.py`, `checks.py` | `upgrade_purchase` and `synthetic_macro_scenario` added; checks for upgrade within ownership, upgrade compatible, purchase date range (G-22) |
| `validation/reconcile.py` | New: financial, unit, ledger, snapshot and ownership identities |
| `contracts/models.py` | G-16: `availability`, `scenario_estimate` with `assumption_ids`, `freshness`, `snapshot_published_at`, `is_current()`; evidence IDs unchanged at defaults |
| Tests | `test_temporal_availability.py` (9), `test_upgrade_checks.py` (4), `test_reconcile.py` (5), `test_evidence_states.py` (11); the valid fixture's expected skips now include the two optional tables it lacks |
| `docs/architecture/adr/0004-governed-commercial-query-coverage.md` | G-21 decision |
| Audit, coverage matrix, plan, traceability, insights, README, PROGRESS, CHANGELOG | Results and assignments |
| `artifacts/evaluation/data_audit/` | Interview seeds 7 and 2026: manifests, validation, audits; reconciliation reports for six builds; scenario S3 reports |

## Design decisions
- **Macro availability at month end:** this matches how the generator uses month m's value for month m. It is recorded as an assumption. A stricter lag can be set later without changing callers.
- **Refuse unclassified tables:** the G-10 defect was a table that silently passed through `truncate()`. Raising an error prevents the same failure for the next new table.
- **Additive contract:** defaults keep current producers valid. New fields at their defaults are left out of the evidence-ID hash, so stored IDs stay valid (tested against IDs computed before the change).
- **`value=None` with `availability="available"` is still allowed:** the merged metric service emits it for undefined ratios. Agent 1 migrates it in A1-DQ1 rather than the contract breaking merged code.

## Data and partition changes
None to any published dataset. Scratch builds only: interview seeds 7 and 2026, scenario S3. No physical partitioning anywhere.

## Insights
I-13, T-19, T-20, T-21 in the register (renumbered when merging `main`). Most important: the validator had never checked two of the 19 tables (T-19), and the supply-constraint setting barely constrains supply (T-20).

## Commands and results
| Command | Result |
|---|---|
| `git rebase origin/main` | 3 documentation conflicts, resolved keeping both sides |
| `gh pr create` | https://github.com/kanishkagupta88666/AgriIntel-AI/pull/13 |
| Generator, interview seeds 7 and 2026 (scratch) | 1,742,981 and 1,722,900 rows; 5.4 s each; 786 and 788 MB peak (`/usr/bin/time -l`) |
| `validation.run` on 6 builds after G-22 | 208 pass, 0 fail, 2 skip each |
| `validation.reconcile` on 6 builds | Every identity passes |
| Truncation on dev seed 42 at 2026-10-31 | Macro rows 122 of 150 visible; the 28 scripted future rows hidden |
| Agent branch tests with the new contract (exports of `feat/product-engineering` `809f7e1`, `feat/agentic-rag` `8f54878`) | Product 237 passed before and after; RAG 159 passed, 10 failed and 8 errors before and after (known: documents absent in an export) |
| Scenario S3 | Validator 208/0; reconciliation passes; lost opportunities +9.8%; units −0.2% |
| `pytest tests -q` | 203 passed, 4 skipped |

## Review findings on PR #13
- The first ADR draft stated 9 questions lack both data and tools; the measured overlap is 7. Corrected before push.
- My first reconciliation version wrongly assumed every opening-stock unit has a shipment row. The validator allows at most one; the identity was corrected and a fixture test added.

## Merge with main and the published snapshot
- `main` moved to `b84c651` (PR #14 published the interview snapshot). Merged `origin/main` into this branch, not rebased, because its commits are already pushed. Conflicts in CHANGELOG, PROGRESS, README and TRACEABILITY were resolved by keeping both sides and stating that the snapshot is published.
- V-01 for the interview snapshot: `data/gold/syn-interview-s42-v1a.2-00e438b8bd/warehouse.duckdb` was opened read-only and compared with the lead's seed-42 scratch Parquet. All 19 tables have equal row counts and equal values once representation is normalised: DECIMAL versus float, `Int64` versus whole-number floats, and null types (product horsepower 49 nulls and upgrade name 150, retail `opportunity_id` 3,543, service `engine_hours` 30,736, all null in both). The only extra column is the derived `wholesale_shipment.is_historical_receipt`.
- G-10 check on published models: the risk model card lists 35 features, none macro or market. Outside the generator and the public-data fetcher, no code references the macro table or market data.

## Limitations and blockers
- Seven of eight robustness scenarios are blocked (audit 9.1), mostly on G-14 (macro path in configuration).
- No public benchmark comparison and no charts yet (A1-DQ13).
- Release dates and regional data need Agent 2 and possibly FRED and NASS API keys from the project lead.
- No question is answerable end to end in the app; readiness is tracked per dimension.

## Next steps
Merge PR #13 after review; hand over A1-DQ1 to A3-DQ3; validate the interview snapshot once Agent 1 publishes it.
