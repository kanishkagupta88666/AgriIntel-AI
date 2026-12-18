# Data layers, physical partitions, lineage and ML splits (generator 2.0 candidate)

Four things are kept apart on purpose: **logical layers** (Bronze, Silver, Gold), **physical storage partitions**, the **analytical schema** (facts and dimensions), and the **temporal ML splits**. Figures are measured on `syn-interview-s42-v2.0-3a0ed2a85d`. All rows are synthetic.

## 1. Logical layers and lineage

| Layer | What it is here | Where | Written by |
|---|---|---|---|
| Source | seeded numpy streams plus `config/generation/*.json` (no files read) | in memory | `pipelines/synthetic/generate.py`, `extensions.py` |
| Bronze | 26 Parquet files, one per table, with `manifest.json` (rows, bytes, SHA-256, schema, date ranges, config hash) | `<out>/interview/` (ignored by Git) | `generate.py` after its own fail-closed internal checks |
| Silver | **logical only**: the typed, key-checked, de-duplicated form that the validator and the metric service assume. It is not materialised, because Bronze is already typed with string ids, DECIMAL(18,2) money and date32 dates | | |
| Gate | independent validator (294 checks) and `validation.reconcile` | `artifacts/validation/` | lead-owned code, run unchanged |
| Gold | one immutable DuckDB file per build plus an `active.json` pointer | `$AGRIINTEL_DATA_ROOT/gold/<build id>/warehouse.duckdb` | `pipelines/gold/publish.py` |
| Candidate package | Bronze + warehouse + checksums + evidence, **outside `gold/`** | `$AGRIINTEL_DATA_ROOT/candidates/schema-v2/<build id>/` | `pipelines/gold/package_candidate.py` |

Lineage of a number: config seed and hash, then generator version, then table SHA-256 in the manifest, then the validator report with the same build id, then the DuckDB `build_info` row, then the metric service result's `data_build_id`. The interactive profile draws the same diagram (section "Data lineage").

## 2. Physical partitions

**There are none.** Each table is a single Parquet file with one row group (zstd). Measured sizes, seed 42:

| table | rows | row groups | bytes |
|---|---:|---:|---:|
| crm_activity | 763,302 | 1 | 5,335,197 |
| parts_transaction | 325,752 | 1 | 3,959,219 |
| crm_opportunity | 156,567 | 1 | 2,009,453 |
| crm_stage_event | 517,395 | 1 | 1,869,884 |
| crm_close_estimate | 350,508 | 1 | 1,839,922 |
| service_record | 131,623 | 1 | 1,824,458 |
| retail_sale | 43,909 | 1 | 1,561,734 |
| inventory_snapshot | 446,260 | 1 | 1,182,134 |
| (18 smaller tables) | 1,000 to 92,843 | 1 | 803 to 840,290 |

Total 23,931,789 bytes. **Rationale:** the whole dataset is 24 MB, the largest table is 5 MB, and every query measured on the warehouse finishes in under 12 ms (`query_latency_v2.json`). Partitioning by month or dealer would create hundreds of tiny files and slow reads. The partition keys that *would* make sense at 100 times this size are `sale_date` month for fact tables and `snapshot_date` for `inventory_snapshot`; no pruning benefit has been measured because none was needed, and this document does not claim one.

## 3. Analytical schema

Grain, keys and relationships are in [DATA_DICTIONARY.md](DATA_DICTIONARY.md) (generated from the validator schema and the build) and drawn in the profile's ERD. Dimensions: territory, dealer, dealer_brand, customer, product, product_compatibility. Facts: wholesale_shipment, retail_sale, inventory_movement, inventory_snapshot (periodic), fleet_ownership, crm_opportunity, crm_stage_event, service_record, parts_transaction, upgrade_purchase, equipment_unit (unit master). v2 facts and plans: crm_activity, crm_close_estimate, financing_offer, product_cost (effective-dated), dealer_cost_assumption, allocation_window (plan), dealer_order. Plans and assumptions (sales_target, allocation_window, dealer_cost_assumption, synthetic_macro_scenario) are never presented as observed results.

## 4. Temporal splits for ML (not storage)

Origins are month-ends. A row's outcome window is (origin, origin + horizon]. `validation.leakage.assign_split` labels it train, validation, test, **purged** (window crosses a partition boundary), **unlabeled** (window ends after 2026-10-31) or **inference** (origin = data end). Horizons: 1 month (demand), 3 months (risk, aftermarket, PTx, conversion), 6 months (replacement, win-back). Counts per split and task are in `label_readiness_v2.json` and `docs/data/DATA_READINESS_REPORT.md` section 6. Leakage prevention: truncation at the origin by availability date (`validation.leakage.truncate`), the dealer feature builder's truncation-invariance check, targets planned on or before the origin, a latest-revision-on-or-before rule for close estimates and costs, and `quoted_product_id` instead of the eventual product.
