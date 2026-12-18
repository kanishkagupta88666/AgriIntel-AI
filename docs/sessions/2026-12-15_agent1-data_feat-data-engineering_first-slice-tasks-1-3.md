# Session report: Agent 1 (Data and ML), first slice, tasks 1 to 3

| Field | Value |
|---|---|
| Session ID | 2026-12-15-agent1-data-s1 |
| Date | 2026-12-15 |
| Agent | Claude Code (Sonnet 5.5), Agent 1: Data Engineering and ML |
| Branch | `feat/data-engineering`, from baseline `5e8cf57` |
| Commits | `9b210b0` (task 1), `87f35ae` (task 2), task 3 is the commit that adds this report (`git log -1 -- docs/sessions/2026-12-15_agent1-data_feat-data-engineering_first-slice-tasks-1-3.md`) |
| Brief | `docs/project/plans/2026-12-13_parallel-launch.md`, Agent 1 tasks 1 to 3 |

## Objective
Make the dev dataset pass the independent validator (rulings C0.2 to C0.5), publish the first immutable DuckDB snapshot (C1, C2), and build the metric service (C4) that Agents 2 and 3 are waiting for. Stop after task 3.

**Agents 2 and 3 can start on the metric service now:** `services/metrics.py` on `feat/data-engineering`, snapshot `syn-dev-s42-v1a.2-7ed5833cc9` published at `$AGRIINTEL_DATA_ROOT/gold/`.

## Implementation changes
| Task | Change | Evidence |
|---|---|---|
| 1 | **Transfers** (C0.3). The demand-triggered same-day transfer was removed. Each week, a dealer whose stock is under 6 weeks of its trailing 8-week sales receives up to 3 units from the same-territory dealer with most surplus (oldest units first). The unit is held 4 to 21 days before the receiver can sell it. Settings: `config/generation/*.json` (`transfer_*`) | 421 transfers (was 60); 0% sold on the transfer day; median 64 days from transfer to sale (318 units sold) |
| 1 | **`days_at_dealer`** added to `inventory_snapshot`; `days_in_stock` stays total age from original receipt | 5,419 of 10,714 snapshot rows of transferred units have `days_at_dealer < days_in_stock` |
| 1 | **Engine hours** (C0.2): one persistent usage intensity per unit (0.7 to 1.3 × family hours per year) | 18,165 readings, 0 decreases (was 2,773 of 17,965) |
| 1 | **Targets** (C0.4): `forecast_horizon_months` = 3 in config; targets through 2027-01 using the existing 2026-10-15 rule | 7,198 rows (was 7,080) |
| 1 | **Manifest** (C0.3, C0.5): `config_hash`, `history_start`, `history_end`, `snapshot_weekday`, `inventory_age_basis`, `forecast_horizon_months`, `retail_usd_basis` | `tests/synthetic/test_generator.py::test_manifest_declares_validator_keys` |
| 1 | `GENERATOR_VERSION` 1a.1 → 1a.2; build ID `syn-dev-s42-v1a.2-7ed5833cc9` | `artifacts/manifests/synthetic_dev_manifest.json` |
| 2 | `pipelines/gold/publish.py`, `database/paths.py` | see data changes |
| 3 | `services/metrics.py`: `get_sales_metrics`, `get_dealer_performance`, `get_inventory_health` | see tests |

## Files and folder responsibilities
- `pipelines/synthetic/` (`generate.py`, `inventory.py`): generator. `expand_snapshots` now optionally carries the stay start.
- `pipelines/gold/`: snapshot publishing ([README](../../src/pipelines/gold/README.md)). `database/paths.py`: data root and `active.json` reader.
- `services/`: metric service ([README](../../src/services/README.md)). `cache.py` is not built.
- `tests/synthetic`, `tests/gold`, `tests/services`: new tests. `tests/services/fixture_snapshot.py` is invented data used only by tests.
- `artifacts/validation/syn-dev-s42-v1a.2-7ed5833cc9.json`: validator report (30 KB).
- Not touched: `validation/`, `tests/independent_validation/`, `contracts/`, `docs/architecture/INTERFACE_CONTRACTS.md`, `.gitignore`, `.claude/`, docs/project/PROGRESS.md, CHANGELOG.md.

## Design decisions
- **Transfers trigger on observed sales velocity**, not on the planning view. A first version using planning stock targets produced 2 transfers in 250 weeks, because the replenishment logic keeps every dealer near its plan.
- **No post-hoc record changes.** All fixes are in event logic. The thresholds are generator parameters, not tuned to the validator's 25% limit: same-day sales are 0% by construction.
- **Publisher shells out to the validator** (`python -m validation.run`) instead of importing it, so the validator stays independent.
- **Model and index IDs in `active.json`** survive a re-publish only when the pointer already names the same data build.
- **Metric service:** point-in-time (`planned_on <= as_of_date`, sales `<= as_of_date`); `ScopeError` for unknown IDs, a scope beyond the snapshot, or non-whole-month periods; null plus warning for zero or missing targets; `is_complete` so a partial period never shows an attainment. Evidence class: sales are `observation`, targets `synthetic_policy` (they are plans). `realized_gap_usd` is named to avoid confusion with C4's projected shortfall.
- **Not done on purpose:** no interview-scale build (the brief says session 2), no cache, no change to the strict xfail.

## Data and partition changes
| Item | Value |
|---|---|
| Bronze, dev | 276,683 rows, 19 Parquet tables, 2,456,678 bytes; generation 0.95 s including validation and write; peak 210 MB RSS (generator process) |
| Gold snapshot | `gold/syn-dev-s42-v1a.2-7ed5833cc9/warehouse.duckdb`, 8,663,040 bytes, 20 tables (19 plus `build_info`); `manifest.json`; `active.json` |
| Publish | 1.33 s; peak 120 MB in the publisher process, 279 MB maximum resident size for the whole command including the validator subprocess (`/usr/bin/time -l`) |
| Row counts | 19 of 19 tables equal their Parquet files (independent recount: 276,683 rows, 0 mismatches) |
| Historical receipts | 321 of 7,235 shipments flagged `is_historical_receipt`; in-period wholesale $1,446,324,363.21 |
| Physical partitioning | None. One DuckDB file; largest table 76,114 rows. Logical layers: Bronze (Parquet), Gold (DuckDB). No Silver for synthetic data. No ML split applied yet |
| Row changes versus 1a.1 | snapshots 73,452 → 76,114; targets 7,080 → 7,198; retail sales 7,159 → 6,997; movements 14,592 → 14,657 |

## Commercial and technical insights
All from the **synthetic** dev build; none is a statement about AGCO or real dealers.

| ID | Type | Finding | Evidence | Limitation |
|---|---|---|---|---|
| A1-01 | Verified observation | Realized retail revenue is 89.7% of target overall: $1,671.4M against $1,863.8M, January 2022 to October 2026 | `get_sales_metrics` total, as_of 2026-10-31 | Targets are generated from trailing sales plus noise; the shortfall comes from the simulator's demand shocks and macro scenario, not from a real planning bias |
| A1-02 | Verified observation | About 60% of dealer-months miss their monthly revenue target (1,160 dealer-months; 59.5% on 1a.1, 60.1% on 1a.2 seed 42, 63.5% seed 7, 61.6% seed 2026). Dealer calendar-quarter miss rate 61.5% (seed 42) | Ad hoc script over the Parquet files (`miss = revenue < target`, target months through 2026-10 with a positive total target); not part of the repository | Task 4 labels use the next-3-month window, so this is a proxy. **A base rate near 60% means the risk model's positive class is the majority**: accuracy is meaningless, so report AUC, calibration and the base-rate baseline |
| A1-03 | Verified observation | Changing transfers, hours and targets moved the miss rate by 0.6 points (seed 42): the fixes did not change the commercial picture | Same script, 1a.1 versus 1a.2 | Single seed for the before/after comparison |
| A1-04 | Technical | Seeds 7 and 2026 exposed a defect that seed 42 hid: a transfer in the final week could be dated after `end_date`. Fixed in the event logic; regression test added | `test_other_seeds_build_and_pass_internal_validation` (fails without the fix, passes with it) | A tiny build did not reproduce it; the test uses the dev profile |
| A1-05 | Technical | The first published snapshot stores `build_info.as_of_date` and `history_start` as text. The publisher is fixed (typed DATE, test added) but the published build is immutable, so the service accepts both forms | `tests/gold/test_publish.py::test_build_info_dates_are_typed_dates` | The next build ID publishes the typed version |
| A1-06 | Technical | The DuckDB snapshot is 3.5 times the size of the Parquet it comes from (8.66 MB against 2.46 MB) | `warehouse_bytes` in the Gold manifest | Irrelevant at this size; revisit at interview scale |
| A1-07 | Technical | Service latency on the dev snapshot, warm file cache, one sample each: sales total 21 ms, dealer performance 12 ms, inventory health 11 ms | Timing in an ad hoc script | **Not a benchmark**: one sample, no concurrency. Cold/warm measurement belongs to the cache task |
| A1-08 | Hypothesis | A realistic hold of 4 to 21 days produces a median of 64 days from transfer to sale, which suggests transferred stock sells slowly because it is sent to dealers with low sales velocity | Same data | Not tested; the 6-week and 10-week cover thresholds are assumptions |

## Commands executed (real results)
```bash
.venv/bin/python -m pipelines.synthetic.generate --config config/generation/dev.json      # build 1a.2: 276,683 rows
.venv/bin/python -m validation.run --data-dir data/bronze/synthetic/dev --report artifacts/validation/syn-dev-s42-v1a.2-7ed5833cc9.json
#   {"pass": 189, "fail": 0, "warn": 0, "skip": 2}  exit 0
#   seeds 7 and 2026 (dev profile, scratch folder): same counts, exit 0
#   baseline 1a.1 on HEAD before the work: {"pass": 184, "fail": 4, "warn": 1, "skip": 2}
.venv/bin/python -m pipelines.gold.publish --bronze data/bronze/synthetic/dev             # 276,683 rows, 8,663,040 bytes
.venv/bin/python -m pytest tests -q -rxs        # 170 passed, 1 failed (strict XPASS), 4 skipped
uv pip check --python .venv/bin/python           # All installed packages are compatible
grep -rnE "(from|import) +pipelines" validation/ tests/independent_validation/   # no matches
```
The 2 validator skips are the optional `market_observation` table, which is part of the public data, not of this build.

## Actual test results
- **170 passed, 1 failed, 4 skipped** (175 collected). The failure is `test_engine_hours_never_decrease_for_a_unit`: **XPASS (strict)**. The fix works and the marker is still in place, as the brief required. **The integration lead removes the marker.**
- The 4 skips need public-data downloads that exist in `AgriIntel-RAG`, not here.
- New tests: 9 collected in `tests/synthetic` (8 functions, one run for 2 seeds), 7 in `tests/gold`, 16 in `tests/services`. The new generator and service tests were written failing first (generator: 7 failed before the change; service: collection error before the module existed). The seed regression test was confirmed to fail without the fix.
- Service tests compare with hand-calculated fixtures, with SQL written directly over the Parquet files, and wholesale revenue with `validation.checks.in_period_wholesale_usd` (real snapshot: $1,446,324,363.21, difference 0.00).
- Secret scan, tracked-file scan for `.env`, keys, DuckDB, Parquet and SQLite files, and the `.gitignore`/`.claude/settings.json` diff: all empty after each commit.

## README updates
Status table (generator, warehouse snapshot, metric service rows); section 8.1 (actual data, validation, snapshot, contract decisions, manifest keys); section 8.3 lineage table; section 22.3 (row counts, validation, size and runtime); section 24.1 tree. Component READMEs: `pipelines/gold/README.md`, `services/README.md`.

## Limitations and blockers
- **No blocker.** Not verified: concurrent readers, cold/warm latency, interview-scale build (deliberately not generated), the three-seed validator run on the interview profile.
- `get_inventory_health` months of supply is a proxy from trailing sales, not a forecast.
- A target total over a partly covered window sums the rows that exist (documented).
- `docs/data/DATA_CONTRACTS.md` and `docs/project/INSIGHTS_REGISTER.md` are not mine to edit; the lead should copy A1-01 to A1-08.
- Published snapshot has text dates in `build_info`; the next build is typed (A1-05).

## Next steps
1. Lead: remove the `xfail` marker (XPASS confirmed), review `feat/data-engineering`, merge when convenient so Agents 2 and 3 can import `services.metrics` (until then they can read `data/gold` with the service from this branch).
2. Lead confirms dev passes, then session 2 starts: interview profile built and validated once, then task 4 (risk and revenue forecast models, truncation-invariance, baselines) and task 5 (`predict_dealer_risk`, `explain_prediction`, `rank_risks`).
