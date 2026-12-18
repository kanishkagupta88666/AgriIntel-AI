# P0.3-R4 · Data and ML consolidation · 16 December 2026

Codex · feat/data-engineering · implementation d2067d1 → 5972952 · independent reference 7721325. **ML approval pending.**

The independent probe previously accepted a replacement manifest, damaged database and two NaN scenario calls. The code now rejects these before returning a mart path or numerical estimate. The existing package contains valid immutable data and no affected runtime code. No replacement package was required. The original gate must be independently repeated on the new code.

## Changes and verification

- `pipelines/gold/marts.py` pins the verified candidate manifest, database and ordered schema. Checks include warehouse identity and origin, exact dependencies and policy, byte length, table inventory and row counts. Unknown unsealed output is trusted only within its creating process. Tests reject missing files, modified bytes, altered schema, wrong build, date and model/policy dependencies.
- `models/operations.py` rejects booleans, strings, nulls, other invalid types, NaN, infinities and out-of-range real inputs. Tests exercise both inclusive endpoints and ordinary values via the opportunity service. The initial row-count check used a removed DuckDB relation method. The initial scenario assertion omitted two-decimal export rounding. Both were corrected before the final runs.
- The exact script from 7721325 exited 0. Focused tests 25 passed in 32.59 s. Full implementation suite with isolated preview 347 passed, four public-file skips in 121.59 s. All 140 installed packages compatible. Ruff passed on the four changed Python files. Staged whitespace and credential-pattern checks passed. The fixture suite creates temporary dev-only data and models as part of its existing setup. No interview regeneration or candidate retraining.
- Isolated installation and rollback passed seven tests in 12.88 s. Shared pointer byte comparison unchanged, SHA256 5711ec09e4b11a2e99609080839b351f664625f99de871838a299a4d47650da2. Candidate SHA256SUMS a3ef88e10f7e4d128d5054c1cc70c9a00acc0a3015e8127c7646a292e57cafd1. Previous SHA256SUMS a292bf340d1f8c0853d8c020e7671f8fe2563302c14f34d9a1d33ffc50dcfe31.
- Three existing schema-v2 packages each returned 44 listed files OK, 312 strict passes, zero failures/warnings, two optional public skips and successful reconciliation. No partition or schema changes. The 26 reported seed-42 counts were checked against DuckDB. Model settings came from the frozen fitted objects and cards. Reviewed results use inspected synthetic periods.
- [Data](../handover/DATA_ENGINEERING_HANDOVER.md), [ML](../handover/ML_ENGINEERING_HANDOVER.md), [context](../handover/CONTEXT.md), README and TRACEABILITY reconcile code and historical claims. No change to intended use. Overall replacement performance still overstates new prospecting quality. Forecast undercoverage and inconsistent win-back confirmation require conservative use.

## Reproduction

Run from AgriIntel-Data with both existing worktrees. The following combines the gate commands into an isolated rehearsal. The preview only reads the shared files. Keep the generated temporary paths outside Git.

```sh
set -eu
I="$(cd ../AgriIntel-AI && pwd)"
B=syn-interview-s42-v2.0-3a0ed2a85d
export W="$I/data/candidates/schema-v2/$B/warehouse.duckdb"
export P="$PWD/data/models/s42-v2-a3ef88e10f7e"
T=$(mktemp -d)
cp "$I/data/gold/active.json" "$T/before"
git show 7721325:scripts/check_ml_reuse.py > "$T/check_ml_reuse.py"
uv pip check --python .venv/bin/python
.venv/bin/python -m models.study.quarantine "$P" --warehouse "$W"
PYTHONPATH=. .venv/bin/python "$T/check_ml_reuse.py"
export ML_PREVIEW="$T/preview"
mkdir -p "$ML_PREVIEW/gold/$B"
ln -s "$W" "$ML_PREVIEW/gold/$B/warehouse.duckdb"
ln -s "$P/models" "$P/marts" "$ML_PREVIEW/"
cp "$P/preview_pointer.json" "$ML_PREVIEW/gold/active.json"
.venv/bin/python -m pytest -q tests/gold/test_marts.py tests/services/test_opportunities.py tests/ml/test_operations.py tests/services/test_candidate_gate.py
.venv/bin/python -m pytest -q
cmp "$T/before" "$I/data/gold/active.json"
```

Run the dataset verification loop in the data handover separately. No production rollback, activation or publication was attempted. Integration owns PROGRESS and CHANGELOG. The next action is a fresh independent decision on 5972952 against the existing immutable package.
