# Independent validation framework (Agent 2)

Validates Agent 1's synthetic Parquet output against `docs/data/DATA_CONTRACTS.md` **without using the
generator's code**, and provides point-in-time leakage checks for gold feature tables.
Fail closed: any `fail` exits 1 and the build must not be promoted.

## Layout (owned by Agent 2)

| Path | Purpose |
|---|---|
| `validation/schema.py` | Contract schema written independently from the contract: columns, kinds, nullability, enums, PKs, FKs |
| `validation/checks.py` | Schema/key, date-range, equipment lifecycle, inventory ledger, CRM, target and market checks; `run_all` |
| `validation/leakage.py` | Outcome-window split/purge, label-window, truncation-invariance, target-known-at-origin and feature/label separation checks |
| `validation/run.py` | CLI; JSON report with row counts, timings, per-check results and samples |
| `tests/independent_validation/` | Hand-built fixture, positive and negative fixtures, hand-calculated ledger, leakage and CLI tests |

## Usage

```
/opt/homebrew/bin/python3.11 -m venv .venv && uv pip sync --python .venv/bin/python --require-hashes requirements.lock
.venv/bin/python -m pytest tests/independent_validation -q
.venv/bin/python -m validation.run --data-dir <build dir> --report artifacts/validation/<build_id>.json
```

## Check catalogue

| Area | Checks |
|---|---|
| Schema | required tables; required columns; non-null mandatory columns; types (string IDs, 5-digit FIPS, dates, Decimal/integer money with floats rejected, ints, bools); enums; non-negative amounts/counts |
| Keys | PK uniqueness (single and composite); every FK including nullable ones (null allowed) |
| Dates | history range per table; opening events on/before start, others on/after; pre-history ownership only for legacy fleet; targets up to history end + 3 months |
| Equipment lifecycle | origin consistency (new/opening_stock/legacy_fleet); manufactured ≤ shipped ≤ received ≤ floor-plan expiry; retail after receipt and manufacture; no duplicate new retail serial; ordered non-overlapping ownership; retail opens ownership on sale date; no ownership before retail; service and unit-linked parts within that customer's ownership; monotonic engine hours; parts lines match their work order |
| Inventory accounting | movement from/to shape by type; per-unit state machine (no sale/transfer from a dealer not holding the unit, no double receipt, nothing after retail); one-to-one shipment↔receipt and sale↔retail movement links; weekly snapshot grid and coverage; **exact** snapshot = movement-derived stock (both directions); snapshot product = unit product; `days_in_stock` by declared basis; floor-plan match; non-negative dealer×product ledger; snapshot counts = opening + receipts − retail + net transfers + adjustments per dealer×product×week (both directions) and in total |
| CRM | contiguous sequence; non-decreasing dates; strictly progressing stages (catches regressions, repeats, second terminal, events after terminal); first event ≥ created_on; every opportunity has events; sale linked only to an opportunity won on/before the sale with same customer/dealer/product; warnings for multi-sale and won-without-sale |
| Targets | month is first-of-month; planned strictly before month; warning for sales without a target |
| Market (if present) | period order; not available before period end; warning for unknown availability |
| Leakage (feature tables) | month-end origins; no labels on incomplete windows; window column convention; split assignment by full outcome window with purging; feature/label column separation; truncation invariance of any feature builder; targets planned by origin |

## Assumptions (to be confirmed by Agent 1; see `AGENT1_INTERFACE_REQUIREMENTS.md`)

1. Same-day movement order opening < receipt < transfer < adjustment < retail (R6).
2. Snapshots are end-of-day stock; a unit sold on a snapshot date is not in that snapshot (R7).
3. Opening-stock age is exact when the unit has a historical receipt, counted from `received_on`;
   without one it is a lower bound, days since the opening event (R7, C0.1).
4. Compatibility status enum is {compatible, incompatible, unknown} (R17).
5. Service records require the customer to own the unit on the service date (R13).

## Verification log

2026-11-30, worktree `AgriIntel-ML`, branch `feat/ml-validation`, Python 3.11.15
(`/opt/homebrew/bin/python3.11`), pandas 3.1.1, pyarrow 26.0.1, numpy 2.4.6, pytest 9.2.0.

- `.venv/bin/python -m pytest tests/independent_validation -q` → **77 passed** (final run
  recorded in the commit report).
- Valid hand fixture: 180 check results, 0 fail, 0 warn, 3 skip (optional tables absent).
- 36 parametrized negative fixtures each assert the **exact** set of failing checks, plus mixed-age-basis
  and structural-skip negative tests; 23-row snapshot and
  ledger values hand-calculated.
- Defects found by the fixtures and fixed during development: CRM step crashed on `np.select`
  dtype and a merge column clash (caught by the fail-closed wrapper); a missing first snapshot week
  went undetected → added `inventory.snapshot_grid_coverage`; undeclared mixed age basis passed →
  now fails; dealer×product ledger compared only groups present in snapshots → now both directions.
- Validator timing (not a dataset; hand fixture replicated 50,000× with suffixed IDs, scratch only,
  not committed): 1,150,000 snapshot rows, 350,000 movements, 400,000 stage events → `run_all`
  **21.1 s**, peak RSS ≈ **2.2 GB** on this Mac (arm64). The only failure in that run was an FK
  artifact of the replication script (suffixed `home_dealer_id`), not a validator defect.

2026-12-13, integration lead, ruling C0.1 (historical receipts):

- Opening stock may keep one pre-history shipment. `dates.range.wholesale_shipment.received_on` now
  rejects pre-history receipts of any other unit **and** in-period receipts of opening stock.
  New check `inventory.opening_movement_link`; age is now exact for these units.
- A historical receipt that is also booked as a `receipt` movement fails (double counting).
  `in_period_wholesale_usd` is the reference value for wholesale revenue without historical receipts.
- 10 new tests; the suite is **87 passed**. No existing test was changed or loosened.
- First run on real generator output, build `syn-dev-s42-v1a.1-34049c12cd`: **exit 1**, 184 pass,
  1 fail (`lifecycle.engine_hours_monotonic`, 2,773 readings), 1 warn (age basis undeclared), 2 skip.
  Before C0.1 it was 180 pass, 4 fail. The remaining failure is a generator defect (C0.2).
- Meter resets are not modelled, so engine hours must never decrease. A reset would need a contract
  change (an explicit reset event) before the validator accepts one.

2026-12-13, integration lead, rulings C0.3 and C0.4 as clarified by the project lead:

- `inventory.days_at_dealer` (new): time held by the current dealer, exact, restarts on transfer.
  `days_in_stock` stays the total inventory age. A missing column fails this check only, so the
  other checks still run.
- `inventory.transfer_holding_period` (new): at most 25% of units retailed after a transfer may sell on
  the transfer day. **The 25% is an assumption**, set in `validation/schema.py`.
- `targets.horizon_coverage` (new): every dealer x family with a target in the last observed month has one
  for each month of the forecast horizon. The upper date limit for targets now comes from the same
  horizon (manifest `forecast_horizon_months`, default 3), not from a fixed offset.
- 9 new tests; the suite is **96 passed**. The hand fixture gained a `days_at_dealer` column, and one
  existing test now also expects the coverage check to be skipped. No check was loosened.
- Build `syn-dev-s42-v1a.1-34049c12cd` under these rules: **exit 1**, 184 pass, 4 fail, 1 warn, 2 skip.
  Engine hours 2,773; no `days_at_dealer` column; 60 of 60 transfers sold the same day; 118 dealer x
  family pairs without a January 2027 target.

2026-12-15, integration lead, after project lead review of PR #6:

- **The 25% limit is a simulation-quality assumption,** not an AGCO rule or a measured industry figure.
  Change it with `--max-same-day-transfer-share`. It is deliberately never read from the manifest, so the
  dataset being judged can't loosen its own check.
- **A manifest may lengthen the forecast horizon but not shorten it.** A declared horizon under 3 months fails
  `targets.horizon_declared`, and coverage is still checked for 3 months. Before this change a producer could
  shrink the required coverage, and a declared 0 crashed the check.
- The holding check matches a direct count on random transfer patterns from 5 seeds.
- 10 new tests; the suite is **106 passed**. Reading the limit from the manifest makes the new test fail.

## Not covered yet

Reproducibility of two generator runs (needs Agent 1's CLI); raw vs derived count reconciliation
across bronze/silver; manifest checksum verification; product compatibility semantics; gold
feature tables (none exist). `docs/project/PROGRESS.md` is shared and was intentionally not edited by Agent 2;
this log is the Agent 2 progress record for the integrator to merge.
