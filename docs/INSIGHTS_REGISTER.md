# Insights register
Maintained by the integration lead. Types: **observation** (measured), **prediction**, **hypothesis**, **proposed action**. No models exist yet, so there are no predictions.

All commercial rows come from the **synthetic** dev build `syn-dev-s42-v1a.1-34049c12cd` (20 dealers, January 2022 to October 2026). They describe the simulator, not any real dealer or AGCO.

## Commercial
| ID | Type | Finding | Evidence and metric | Implication | Limitations |
|---|---|---|---|---|---|
| I-01 | Observation, synthetic | Dealers missed their 3-month retail target in 79.5% of training windows, 40.0% of validation windows and 46.9% of test windows | `retail_sale` vs `sales_target`: 302/380, 80/200 and 75/160 dealer-windows; splits follow ML_METHODOLOGY section 1 | The risk label has both classes and no dealer always or never misses (range 51% to 76%), so it can be modelled | Only 20 dealers with overlapping windows. The base rate shifts sharply after training, so calibration must be checked |
| I-02 | Observation, synthetic | Portfolio retail attainment was 94.3% (2022), 69.6% (2023), 82.9% (2024), 112.1% (2025) and 104.7% (2026 to October) | Σ `retail_usd` / Σ `target_retail_usd` | Targets built on the strong 2022 period look too high in 2023; a possible story for ACT-10 (review target assumptions) | The cause is a hypothesis. The simulator's target rule and demand curve produce this pattern by design |
| I-03 | Observation, synthetic | Aged stock is small: 23 of 228 units over 180 days, 2 over 365 | Snapshot of 2026-10-25, `days_in_stock` | Lead the first demo with target risk, not aging | Dev scale only; recheck at interview scale |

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
| T-04 | Observation | XGBoost can't load on this Mac until `libomp` is installed | Wheel links to a missing Homebrew path | Blocks P0.3 until approved; see `DEPENDENCIES.md` |
| T-05 | Observation | The dev dataset has no physical Parquet partitioning; every table is one file with one row group | 19 files, 2.43 MB | No query pruning exists or is needed at this size. Reconsider only if interview-scale queries measure slow |
