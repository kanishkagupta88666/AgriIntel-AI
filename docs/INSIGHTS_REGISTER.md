# Insights register
Maintained by the integration lead. Types: **observation** (measured), **prediction**, **hypothesis**, **proposed action**. No models exist yet, so there are no predictions.

All commercial rows come from the **synthetic** dev build `syn-dev-s42-v1a.1-34049c12cd` (20 dealers, January 2022 to October 2026). They describe the simulator, not any real dealer or AGCO.

## Commercial
| ID | Type | Finding | Evidence and metric | Implication | Limitations |
|---|---|---|---|---|---|
| I-01 | Observation, synthetic | Dealers missed their 3-month retail target in 79.5% of training windows, 40.0% of validation windows and 46.9% of test windows | `retail_sale` vs `sales_target`: 302/380, 80/200 and 75/160 dealer-windows; splits follow ML_METHODOLOGY section 1 | The risk label has both classes and no dealer always or never misses (range 51% to 76%), so it can be modelled | Only 20 dealers with overlapping windows. The base rate shifts sharply after training, so calibration must be checked |
| I-02 | Observation, synthetic | Portfolio retail attainment was 94.3% (2022), 69.6% (2023), 82.9% (2024), 112.1% (2025) and 104.7% (2026 to October) | Σ `retail_usd` / Σ `target_retail_usd` | Targets built on the strong 2022 period look too high in 2023; a possible story for ACT-10 (review target assumptions) | The cause is a hypothesis. The simulator's target rule and demand curve produce this pattern by design |
| I-03 | Observation, synthetic | Aged stock is small: 23 of 228 units over 180 days, 2 over 365 | Snapshot of 2026-10-25, `days_in_stock` | Lead the first demo with target risk, not aging | Dev scale only; recheck at interview scale |
| I-04 | Observation, synthetic | All 60 simulated dealer transfers are sold on the day of transfer; none enters the receiving dealer's weekly stock | `inventory_movement` joined to `inventory_snapshot`: 0 rows on or after the transfer date | The simulator only moves stock to fill a waiting sale (`generate.py`, `transfer_probability` branch), so ACT-01 (trade surplus stock) has no history for its "sold within 60 days" outcome. Agent 1 is adding rebalancing transfers (C0.3) | Simulator design, not market behaviour. Remeasure I-01 to I-05 on the new build |
| I-05 | Observation, synthetic | Manufacturer wholesale revenue is $1,464.3M over the history; 321 historical receipts ($64.3M) must be left out or it is overstated by 4.4% | `wholesale_shipment` by `received_on` and unit origin | Any wholesale KPI needs the C0.1 filter | Dated by receipt; the contract has no invoice date |

## Public context
| ID | Type | Finding | Evidence | Implication | Limitations |
|---|---|---|---|---|---|
| P-01 | Observation, public | 21 documents and 2,794 market observations are cached; all 28 source files match their recorded SHA-256 | `data/manifests/*.csv` on `feat/agentic-rag` | Retrieval work can start without new downloads | National series only. 2,683 of 2,794 rows have no release date, so they can't be used as strict point-in-time features |

## Technical
| ID | Type | Finding | Evidence | Consequence |
|---|---|---|---|---|
| T-01 | Observation | Each branch passes its own tests, but the independent validator rejects the generated data | 11/11 and 77/77 tests pass; `validation.run` on dev: 180 pass, **4 fail**, 1 warn, 2 skip | The generator's own checks missed a real defect (engine hours fall for some units). Integration needs rulings C0.1 to C0.5 in `INTERFACE_CONTRACTS.md` |
| T-02 | Observation | The dev dataset is fully reproducible | A rebuild in a scratch folder matched all 19 table checksums | Data can be regenerated per machine instead of stored in Git |
| T-03 | Observation | Monthly unit targets round to 0 in 2,520 of 7,080 rows | `target_retail_units` | Use USD attainment. Monthly unit attainment per family is unreliable |
| T-04 | Resolved | XGBoost could not load without `libomp`. Installed 23.1.7; CPU fit and predict pass | `DEPENDENCIES.md`, Verification | P0.3 is unblocked |
| T-05 | Observation | The dev dataset has no physical Parquet partitioning; every table is one file with one row group | 19 files, 2.43 MB | No query pruning exists or is needed at this size. Reconsider only if interview-scale queries measure slow |
| T-06 | Observation | With ruling C0.1 applied, the dev build fails one check instead of four | `validation.run`: 184 pass, **1 fail** (`lifecycle.engine_hours_monotonic`, 2,773 readings), 1 warn, 2 skip | The dataset is still **not validated**. The fix belongs in the generator (C0.2) |
| T-07 | Observation | Both stock-age bases fit the dev data, so "age from original receipt" is declared but untested | Validator run with each basis: same result. Cause: I-04 | Recheck when stock-balancing transfers exist |
| T-08 | Observation | One 75-token live Gemini call took 21.9 s | `scripts/gemini_smoke.py`, `gemini-3.8-flash`, one sample | A multi-step Copilot could be too slow to demonstrate. Agent 2 measures properly and compares a Flash-Lite model |
| T-09 | Observation | A RAG test failed in any checkout without the downloaded documents; found by the merge rehearsal | `tests/test_public_data.py` in a clean clone | Fixed. Rehearse merges in a clean clone, not a working checkout |
| T-10 | Observation | Stricter checks for the clarified rulings raise the dev build's failures from 1 to 4 | Validator in PR #6: engine hours 2,773; `days_at_dealer` missing; 60 of 60 same-day transfer sales; 118 missing January 2027 targets | More failures here mean better checks, not worse data. The generator's own validation passes all of this, which is why the judge stays independent |
| T-11 | Observation | The 4 tests skipped on `main` pass when their files are present | `AgriIntel-RAG`: 123 passed, 0 skipped, 1 expected failure | Run the full suite there before every merge; a skip is not a pass |
