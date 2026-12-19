# Data engineering handover · 16 December 2026

> **Historical record.** The v2 seed-42 build described here is the one the live application uses. The shared pointer is still v1a.2. Current state: [final handover](FINAL_PROJECT_HANDOVER.md).

**Decision boundary.** Integration accepted generator 2.0 for ML development at `6c8e7ed`. The shared snapshot remains `syn-interview-s42-v1a.2-00e438b8bd` (1,717,914 rows). No production data or real customer identities are used. For the current gate see [context](CONTEXT.md), [ML](ML_ENGINEERING_HANDOVER.md) and the [requirement register](../architecture/TRACEABILITY.md). README sections 8–9 and 20–25 govern. The dates in the implementation plan describe its original sequence.

## What the data layer delivers

Regional and district managers need a reproducible sales, target, inventory and customer history for diagnosis and human review. The original interview scale was about 1.8M rows. Generator 2.0 adds genuine simulator events, including engagement, financing and revisions, bringing seed 42 above 3.2M without padding. The 5M stress profile is pending. V1 remains readable. Never attach v2 models to v1.

| Dataset | History and use | Rows | Parquet bytes |
|---|---|---:|---:|
| syn-interview-s42-v2.0-3a0ed2a85d | Jan 2022–Oct 2026, frozen primary | 3,214,774 | 23,931,789 |
| syn-interview-s7-v2.0-61868c870f | Same dates, inspected robustness | 3,227,556 | 23,852,288 |
| syn-interview-s2026-v2.0-dffae65623 | Same dates, inspected robustness | 3,219,584 | 23,900,775 |

**Synthetic enterprise source.** `config/generation/`, `pipelines/synthetic/generate.py` and `extensions.py` create seeded territory, dealer, farm and equipment populations, seasonal demand, stochastic buying cycles, transactions, ownership and operations. Schema changes landed at `392a45c`, `60bda5e` and `6537776`. The separate extension stream adds CRM activity, close revisions, financing offers, product costs, dealer assumptions, allocation windows and orders. See [schema v2](../data/DATA_SCHEMA_V2.md) and the [dictionary](../data/DATA_DICTIONARY.md) for all fields, types and nullability.

**Assumptions.** Demand multipliers, seasonality, replacement hazards, compatible upgrades, geographic codes, price response, distances, costs and buying behavior simulate mechanisms. For example, annual plans use the preceding October–September sales, seasonal shares, 4% growth and 0.06 noise. The planner has no future macro signal. No effect size here is an industry benchmark.

**Public evidence.** `data/manifests/public_data_sources.csv` and `public_documents.csv` record the separate acquisition effort under `pipelines/public_data/`. The audited snapshot listed seven successful market sources of nine and 21 documents, including 16 AGCO-brand documents. NASS access and AEM history were incomplete. Regional coverage, vintage/release dates, competitor sources and missing-public-data handling remain gaps. These manifests do not establish current file availability. No public rows enter the three model warehouses. Missing evidence requires abstention.

## Measured primary schema

Counts below were checked against the read-only warehouse. A column on the left of an arrow references the parent key on the right. The history uses serial numbers to connect equipment movement, ownership, service and resale. Distinguish dealer territory from customer home dealer and quoted from purchased product.

| table | type | rows | primary key | foreign keys | purpose |
|---|---|---:|---|---|---|
| [territory](../data/DATA_DICTIONARY.md#territory) | Dimension | 5 | territory_id | - | Five sales territories, the top of the dealer hierarchy used for regional roll-ups. |
| [dealer](../data/DATA_DICTIONARY.md#dealer) | Dimension | 120 | dealer_id | territory_id→territory.territory_id | Dealers with territory, state, capacity (units of stock they can hold) and size band, the unit of target-miss analysis. |
| [dealer_brand](../data/DATA_DICTIONARY.md#dealer_brand) | Dimension bridge | 207 | dealer_id, brand | dealer_id→dealer.dealer_id | Which brands each dealer carries, limits which product families a dealer can sell. |
| [customer](../data/DATA_DICTIONARY.md#customer) | Dimension | 15,000 | customer_id | home_dealer_id→dealer.dealer_id | Farm customers with home dealer, location, crop segment and acres, drives demand, service and parts volume. |
| [product](../data/DATA_DICTIONARY.md#product) | Dimension | 158 | product_id | - | Products (whole goods and PTx upgrades) with family, horsepower band and simulated list price. |
| [product_compatibility](../data/DATA_DICTIONARY.md#product_compatibility) | Dimension bridge | 1,200 | base_product_id, upgrade_product_id | base_product_id→product.product_id, upgrade_product_id→product.product_id | Which upgrade (PTx) products fit which base products, evidence_id points at a source record. |
| [equipment_unit](../data/DATA_DICTIONARY.md#equipment_unit) | Fact (unit master) | 88,753 | unit_id | product_id→product.product_id | One row per serialised machine ever in the simulation: product, manufacture date, origin (new, opening stock, legacy fleet). |
| [fleet_ownership](../data/DATA_DICTIONARY.md#fleet_ownership) | Fact (history) | 87,322 | ownership_id | unit_id→equipment_unit.unit_id, customer_id→customer.customer_id | Who owned which unit and when, includes the legacy installed fleet and trade-ins. |
| [wholesale_shipment](../data/DATA_DICTIONARY.md#wholesale_shipment) | Fact | 45,340 | shipment_id | unit_id→equipment_unit.unit_id, dealer_id→dealer.dealer_id | Manufacturer-to-dealer shipments (wholesale). Receipts dated before history start are opening stock, not in-period wholesale. |
| [retail_sale](../data/DATA_DICTIONARY.md#retail_sale) | Fact | 43,909 | sale_id | unit_id→equipment_unit.unit_id, dealer_id→dealer.dealer_id, customer_id→customer.customer_id, opportunity_id→crm_opportunity.opportunity_id, finance_offer_id→financing_offer.offer_id | Retail sales of units to customers: net price after discount, discount, finance flag, optional link to the won CRM opportunity. |
| [inventory_movement](../data/DATA_DICTIONARY.md#inventory_movement) | Fact (ledger) | 92,843 | movement_id | unit_id→equipment_unit.unit_id, from_dealer_id→dealer.dealer_id, to_dealer_id→dealer.dealer_id | Dealer stock ledger: receipt, transfer, retail, adjustment events. Weekly snapshots are derived from it. |
| [inventory_snapshot](../data/DATA_DICTIONARY.md#inventory_snapshot) | Fact (periodic snapshot) | 446,260 | snapshot_date, unit_id | unit_id→equipment_unit.unit_id, dealer_id→dealer.dealer_id, product_id→product.product_id | Weekly dealer stock by unit with total age (days_in_stock) and age at the current dealer (days_at_dealer). |
| [crm_opportunity](../data/DATA_DICTIONARY.md#crm_opportunity) | Fact | 156,567 | opportunity_id | customer_id→customer.customer_id, dealer_id→dealer.dealer_id, product_id→product.product_id, quoted_product_id→product.product_id | Sales opportunities, created going forward (generator 1a.3+): customer, dealer, product quoted and value. |
| [crm_stage_event](../data/DATA_DICTIONARY.md#crm_stage_event) | Fact (events) | 517,395 | stage_event_id | opportunity_id→crm_opportunity.opportunity_id | Stage history of each opportunity: lead, quote, negotiation, won, lost. Absence of a terminal stage means open. |
| [service_record](../data/DATA_DICTIONARY.md#service_record) | Fact | 131,623 | service_id | unit_id→equipment_unit.unit_id, customer_id→customer.customer_id, dealer_id→dealer.dealer_id | Service visits per unit with engine hours reading, type and labor revenue. |
| [parts_transaction](../data/DATA_DICTIONARY.md#parts_transaction) | Fact | 325,752 | parts_id | service_id→service_record.service_id, customer_id→customer.customer_id, dealer_id→dealer.dealer_id, unit_id→equipment_unit.unit_id | Parts lines attached to service or sold over the counter, with category and net revenue. |
| [upgrade_purchase](../data/DATA_DICTIONARY.md#upgrade_purchase) | Fact | 6,815 | upgrade_id | customer_id→customer.customer_id, dealer_id→dealer.dealer_id, unit_id→equipment_unit.unit_id, upgrade_product_id→product.product_id | PTx upgrade purchases for existing units (cross-sell history). |
| [sales_target](../data/DATA_DICTIONARY.md#sales_target) | Plan | 42,822 | dealer_id, product_family, month | dealer_id→dealer.dealer_id, product_family→product.product_family | Monthly retail revenue and unit targets by dealer and family, with the date each target was planned (point-in-time). |
| [synthetic_macro_scenario](../data/DATA_DICTIONARY.md#synthetic_macro_scenario) | Scenario (synthetic) | 150 | month, series_id | - | Monthly synthetic interest rate and crop price index. A scripted scenario, never a public observation. |
| [crm_activity](../data/DATA_DICTIONARY.md#crm_activity) | Fact (events) | 763,302 | activity_id | customer_id→customer.customer_id, dealer_id→dealer.dealer_id, opportunity_id→crm_opportunity.opportunity_id | Customer/dealer engagement events: visits, calls, demos, campaigns, service contacts. Optional link to an opportunity, outcome may be missing. |
| [crm_close_estimate](../data/DATA_DICTIONARY.md#crm_close_estimate) | Fact (append-only) | 350,508 | estimate_id | opportunity_id→crm_opportunity.opportunity_id | Revisions of an opportunity's expected close date. The estimate in force at an origin is the latest with effective_date on or before it. |
| [financing_offer](../data/DATA_DICTIONARY.md#financing_offer) | Fact | 37,362 | offer_id | opportunity_id→crm_opportunity.opportunity_id, customer_id→customer.customer_id, dealer_id→dealer.dealer_id | Financing offers (rate, term, down payment) made on opportunities, the accepted offer is the executed financing of a retail sale. |
| [product_cost](../data/DATA_DICTIONARY.md#product_cost) | Fact (effective-dated) | 781 | cost_id | product_id→product.product_id | Manufacturer cost and dealer cost per product, effective-dated. Synthetic assumptions. |
| [dealer_cost_assumption](../data/DATA_DICTIONARY.md#dealer_cost_assumption) | Plan / assumption | 3,994 | assumption_id | dealer_id→dealer.dealer_id | Per-dealer yearly transport cost per mile, fixed operating cost and per-family incentive budget. Synthetic assumptions. |
| [allocation_window](../data/DATA_DICTIONARY.md#allocation_window) | Plan | 14,040 | window_id | dealer_id→dealer.dealer_id, product_family→product.product_family | Quarterly planned allocation of units per dealer and family, dated before the window, never revised. |
| [dealer_order](../data/DATA_DICTIONARY.md#dealer_order) | Fact (events) | 42,546 | order_id | dealer_id→dealer.dealer_id, product_id→product.product_id | Dealer replenishment orders with requested, filled and cancelled quantity and the last fill date. |

## Storage and query boundaries

1. Bronze lives in the isolated dataset package under `bronze/`. One Zstandard Parquet file and one row group per table, plus manifest with seed, config, dates and hashes. At 24 MB total and 5.34 MB for the largest file, monthly directories would add small-file overhead. There is no physical date partition pruning claim.
2. Synthetic Silver is logical. Validation enforces types, keys, uniqueness and required relationships before Gold loading. Public cleaning follows its own pipeline. Keep sources and evidence classes separate.
3. `pipelines/gold/publish.py` constructs DuckDB and a build_info identity row. The candidate's warehouse is 49,557,504 bytes. The 26 business tables exclude build_info from totals. `database/paths.py` resolves AGRIINTEL_DATA_ROOT or checkout data. Published readers use gold/active.json and gold/&lt;build&gt;/warehouse.duckdb. Candidate packages remain outside this tree. See [lineage](../data/DATA_PARTITIONS_AND_LINEAGE.md).
4. `pipelines/features/` and `models/features.py` form prediction panels. Outcome partitions are chronological, independent of disk layout. `pipelines/gold/marts.py` produces a second analytical database. Shared `services/metrics.py` supplies scoped metrics with evidence and freshness. The archived query_latency_v2.json covers 15 local warm queries, seven repetitions, median range 0.3–11.4 ms and maximum 11.5 ms. This measures neither dashboard nor hosted latency.

## Evidence and business checks

- Strict v2 validation (`e06ee42`) and independent reconciliation passed on all three packages. Earlier author reports counted 294 checks. The current strict gate counts 312 passes and two optional public skips per seed. See the [session](../sessions/2026-12-16_data_ml_consolidation.md). The archived determinism check compared repeated seed-42 builds. This handover used existing files only for interview evidence.
- Primary wholesale invoices in period total $8,970,517,161.98 after excluding 1,961 opening receipts. Net retail equals $11,019,486,393.72 gross less $626,296,267.11 discounts. Never add retail and wholesale. Matching target attainment is undefined on missing or zero targets. Inventory movement balances 1,961 opening + 43,379 receipts − 43,909 sales − 45 adjustments = 1,386 closing. The 3,549 transfers move stock within the network. The last weekly snapshot on October 25 has 1,475 units. Reconcile to its own cutoff before comparing to month end. See package evidence/*.reconcile.json.
- `validation/leakage.py` and `pipelines/gold/temporal_integrity.py` enforce origin availability. The seed-42 evidence tests six truncations from March 2023 through July 2026. Use stage events, quoted product, activity known at origin, latest effective close estimate, offers without final status, effective costs and only plans already issued. Exclude later revisions, future observations and immature outcomes. Never join all revisions directly to sales.
- CRM moved from retrospective generation to forward event history. About 69% of next-quarter sales already have an open opportunity. Sixteen percent of opportunities finish on another product. A model trained on the final item would leak information and overstate prospecting value. The replacement revision reduced trade-ins under one year from 8.9% to 0.35%. These are simulator diagnostics.
- The 2023 demand decline followed plans based on stronger prior activity. Dealer-family misses ranged from 78–82% across seeds that year. Separate this plan-grain observation from dealer-level ML prevalence. Missing stockout reasons prevent estimating lost demand.
- Legacy ownership predates some launches. Preserve known unit history while masking unavailable identity and eligibility until launch (`48a5b8a`). Unknown compatibility abstains. No retroactive repair of the approved files. Scenario runs (`bf14208`) exercise rate, demand, supply and launch changes. S5 requires downstream consumers. S7 remains monitor-only.
- The 136-question data audit recorded 68 ready, 44 limited, eight gaps and 16 designed abstentions. Gaps are INV-09, CMP-02/05, GEO-04/06, NBA-04/06 and FOR-06. The data assessment does not certify application answers. See [readiness sections 3–10](../data/DATA_READINESS_REPORT.md) and [coverage](../data/DATA_QUESTION_COVERAGE.md).

## Reproduce the checks without publishing

Run in AgriIntel-Data using the locked virtual environment. Keep generated content outside Git. The sibling path is the existing integration candidate store. The dataset-level checksums, independent validator and reconciliation test different properties.

```sh
set -e
for B in ../AgriIntel-AI/data/candidates/schema-v2/syn-interview-*-v2.0-*; do
  (cd "$B" && shasum -a 256 -c SHA256SUMS)
  .venv/bin/python -m validation.run --strict-v2 --data-dir "$B/bronze"
  .venv/bin/python -m validation.reconcile --data-dir "$B/bronze"
done
```

For a future authorized reproduction only, use a disposable checkout and an empty scratch directory. The generator also writes an artifacts/manifests copy. Use the package config for the chosen seed. Never target shared Gold. No regeneration is required for re-verification.

```sh
B=../AgriIntel-AI/data/candidates/schema-v2/syn-interview-s42-v2.0-3a0ed2a85d
scratch=$(mktemp -d)
.venv/bin/python -m pipelines.synthetic.generate --config "$B/config.json" --out "$scratch"
.venv/bin/python -m pipelines.gold.verify_build --data-dir "$scratch/interview" --compare "$B/bronze"
```
