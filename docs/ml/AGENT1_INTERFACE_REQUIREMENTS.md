# Interface requirements for Agent 1 (synthetic data generator)

From: Agent 2 (independent validation and ML). These are what `validation/` checks or what the
models need. "Checked" = enforced by `python -m validation.run` today; "Requested" = not yet
enforceable, needed for modeling. Proposed changes to `docs/data/DATA_CONTRACTS.md` are for the owner of
that file to accept or reject; Agent 2 has not edited it.

## How the validator consumes your output (Checked)

```
.venv/bin/python -m validation.run --data-dir <build dir> --report <path>.json
```
Exit code 0 = all checks pass; 1 = at least one failure (fail closed). Warnings do not fail.

| ID | Requirement | Status |
|---|---|---|
| R1 | One Parquet file `<table>.parquet` (or directory `<table>/`) per contract table in one build directory, table and column names exactly as in the contract. `market_observation` and `product_compatibility` optional. | Checked |
| R2 | Types: IDs and FIPS as strings (FIPS 5 digits); dates as Parquet `date32` (or timestamp); money as `decimal(18,2)` or integer cents (**float money fails**); counts/sequence/days as int64; `finance_flag` bool. Mandatory columns non-null; amounts and counts ≥ 0. | Checked |
| R3 | `manifest.json` in the build directory with at least `build_id`, `seed`, `config_hash`, `history_start`, `history_end`, `inventory_age_basis` (`original` by ruling C0.3), `forecast_horizon_months`, row counts; plus items requested below. | Partly checked (history bounds, age basis read) |
| R4 | Unit origins: `new` ≤ 1 shipment and no opening event; `opening_stock` exactly one `opening` movement on/before history start and at most one shipment, which must be a **historical receipt** (received before history start, same dealer, referenced by the opening movement, no `receipt` movement; ruling C0.1); `legacy_fleet` owned (≥1 ownership row), never shipped, moved or retailed new. Only legacy ownership may start before history start. | Checked |
| R5 | Movements: `receipt.source_event_id = shipment_id` with same unit, `event_date = received_on`, `to_dealer_id = dealer_id`; `retail.source_event_id = sale_id` with same unit, `event_date = sale_date`, `from_dealer_id = dealer_id`; transfer = one row with different from/to; adjustment exactly one of from/to; opening/receipt only `to`, retail only `from`. One-to-one links both ways. | Checked |
| R6 | Same-day movements of one unit are interpreted in the order opening < receipt < transfer < adjustment < retail. If you need another order, add an `event_seq` column and tell Agent 2. | Checked (assumed order) |
| R7 | Snapshots = **end-of-day** stock on one fixed weekday, every 7 days without gaps, covering the first to the last movement week; snapshot rows must equal movement-derived stock exactly (unit, dealer, product), floor-plan expiry equals the shipment's, `days_at_dealer` counts from arrival at the current dealer (C0.3), `days_in_stock` follows the declared basis (opening stock: ≥ days since opening event). Declare `snapshot_weekday`. | Checked (weekday not yet) |
| R8 | Targets: `month` = first day of month; `planned_on` < month **and** ≤ end of month M−3 so every 3-month origin knows its window's targets (e.g. annual plan by prior 30 Sep). Emit targets for every month of the declared forecast horizon after history end (through **2027-01** for the 2026-10-31 origin and 3 months). Emit explicit zero-target rows for families a dealer carries; absence means "not applicable". | `planned_on < month` and month format checked; M−3 rule checked when labels are built |
| R9 | Declare whether `retail_usd` is net of `discount_usd`, and that `target_retail_usd` uses the same basis. | Requested |
| R10 | CRM: `sequence` 1..n contiguous; stages strictly progress lead < quote < negotiation < terminal (skips allowed); at most one terminal (won/lost), always last; first event ≥ `created_on`; a sale's `opportunity_id` must be **won** on/before the sale with the same customer, dealer and product. Declare whether one opportunity may yield several sales. | Checked (multi-sale and won-without-sale are warnings) |
| R11 | For precision-ag labels: a `upgrade_purchase` table (upgrade_purchase_id, customer_id, unit_id, upgrade_product_id, dealer_id, purchase_date, net_usd) and `product.product_kind` ∈ {whole_good, upgrade}; document how upgrade purchases are simulated, and do not draw them from a scoring heuristic that Agent 2 will evaluate. | Requested |
| R12 | Optional for replacement labels: `fleet_ownership.end_reason` (trade_in/sold/scrapped) and `replaced_by_sale_id`. | Requested |
| R13 | Engine hours non-decreasing per unit over service dates; document the simulated service interval (hours or months) used for "service due". Service and unit-linked parts only while that customer owns the unit; parts lines on a work order share its customer and unit. | Monotonic hours, ownership coverage and parts/service match Checked; interval Requested |
| R14 | Dealer location for transfer costs: county centroid lat/lon (from public data, labeled) or a synthetic distance matrix labeled synthetic. | Requested |
| R15 | No generator latent variables (dealer performance, propensities, shock draws) in contract tables. Optionally write them to a separate `_truth/` directory that the gold layer never reads. | Requested |
| R16 | Document the target-setting rule; record realized dealer 3-month miss rate per year in the manifest as a diagnostic (do not tune it to model results). | Requested |
| R17 | Declare enumerations in the manifest for size_band, crop_segment, service_type, parts category, acquisition_type, product_family, hp_band, compatibility status (validator assumes compatible/incompatible/unknown). | Requested |
| R18 | Date ranges: shipments received, retail, snapshots, CRM, service, parts within history; opening events on/before history start; other movements on/after it. If legacy service history before 2022 is generated, declare it so the validator adds a documented exception. | Checked |
| R19 | Never pad or duplicate rows to reach target volumes; report actual counts. | Manifest review |

## Suggested acceptance step for Phase 1A

Agent 1 runs the validator on the dev build and records the report summary in docs/project/PROGRESS.md; any
disagreement with a check is raised as an issue rather than by editing `validation/`.
