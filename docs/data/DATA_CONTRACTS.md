# Data contracts — v1
The v1 contracts below preserve the original assumptions. See [schema v2](DATA_SCHEMA_V2.md) for the integrated data and [the verification report](../sessions/2026-12-16_integration-lead_integrate-verified-handover_final-data-readiness-gate-v2.md) for measured counts.

**Rulings (2026-12-13, details in `INTERFACE_CONTRACTS.md` C0):**
- **Historical receipts:** opening stock keeps its pre-2022 shipment row for its acquisition date. It is counted once, by the `opening` movement, and is never in-period wholesale.
- **Engine hours** never decrease per unit. No meter resets are modelled.
- **Stock age:** `days_in_stock` counts from the original receipt and transfers don't reset it. `days_at_dealer` counts from arrival at the current dealer.
- **Transfers** must include units that the receiving dealer holds before selling, not only same-day sales.
- **Targets** cover every month of the forecast horizon after the last observed month (through 2027-01 for a 3-month horizon from 2026-10-31). They are plans, not outcomes.
- **`retail_usd`** is net of `discount_usd`; targets use the same basis.

## Scope and reproducibility
Seed 42 by default. Simulate US territories (Corn Belt, Great Plains, Upper Midwest, South, West); synthetic identifiers and names, no real dealer/customer identities. Currency USD. History 2022-01-01 through 2026-10-31 inclusive, month-end scoring snapshots. Generate opening inventory and pre-2022 installed fleet as explicit opening state. Dates ISO; numeric prices in integer cents or DECIMAL(18,2), never float for accounting. IDs stable strings, FIPS as 5-character strings. Store source_kind and build_id in manifest or records; no fake real data. Configurable dev (small), interview (target), stress (optional, not claimed until executed) with coherent parameters; seed and config hash recorded.

## Core tables
PK = primary key, FK = foreign key. All mandatory fields non-null unless noted. Every fact has a declared grain.
| Table / grain | Columns (minimum) | Target |
|---|---|---:|
| territory / territory | territory_id PK, name | 5 |
| dealer / dealer | dealer_id PK, territory_id FK, state, county_fips, capacity_units, size_band, opened_on | 120 |
| dealer_brand / dealer x brand | dealer_id FK, brand, PK pair | variable |
| customer / farm account | customer_id PK, home_dealer_id FK, county_fips, state, crop_segment, acres, registered_on | 15,000 |
| product / configuration | product_id PK, brand, product_family, hp_band, horsepower nullable, simulated_list_price_usd | 150 |
| equipment_unit / unique serial | unit_id PK, product_id FK, manufactured_on, origin (opening_stock/new/legacy_fleet) | ~50,000 new + opening/legacy |
| fleet_ownership / ownership interval | ownership_id PK, unit_id FK, customer_id FK, start_date, end_date nullable, acquisition_type | variable |
| wholesale_shipment / received unit | shipment_id PK, unit_id FK, dealer_id FK, shipped_on, received_on, invoice_usd, floorplan_expiry_on nullable | ~50,000 |
| retail_sale / new unit retail event | sale_id PK, unit_id FK, dealer_id FK, customer_id FK, sale_date, retail_usd, discount_usd, finance_flag, opportunity_id FK nullable | ~45,000 |
| inventory_movement / unit event | movement_id PK, unit_id FK, event_date, event_type (opening/receipt/retail/transfer/adjustment), from_dealer_id nullable, to_dealer_id nullable, source_event_id | variable |
| inventory_snapshot / unit x week in dealer stock | snapshot_date + unit_id PK, dealer_id FK, product_id FK, days_in_stock (total age), days_at_dealer (time at current dealer), floorplan_expiry_on nullable | ~1,200,000 |
| crm_opportunity / opportunity | opportunity_id PK, customer_id FK, dealer_id FK, product_id FK, created_on, quoted_value_usd | ~75,000 |
| crm_stage_event / stage transition | stage_event_id PK, opportunity_id FK, event_date, stage (lead/quote/negotiation/won/lost), sequence | variable |
| service_record / work order | service_id PK, unit_id FK, customer_id FK, dealer_id FK, service_date, engine_hours nullable, service_type, labor_usd | ~100,000 |
| parts_transaction / parts line | parts_id PK, service_id FK nullable, customer_id FK, dealer_id FK, unit_id FK nullable, transaction_date, category, quantity, net_usd | ~250,000 |
| sales_target / dealer x family x month | dealer_id + product_family + month PK, target_retail_usd, target_retail_units, planned_on | ~35,000 (depends on supported families) |
| market_observation / source x series x geography x period x vintage | observation_id PK, source_id, series_id, geography_type, geography_id, period_start, period_end, available_on nullable, value, unit, vintage_id, source_url | variable, public only |
| product_compatibility / base family x upgrade | base_product_id FK, upgrade_product_id FK, status, evidence_id, source_kind | variable; synthetic rules explicitly marked |

Unit snapshots represent whole-goods stock, not parts or digital upgrades. Use product families such as high-HP/4WD tractors, mid/utility/compact tractors, combines, hay/forage, planters, sprayers; define mutually exclusive categories and HP band separately. PTx/parts/service modeled as compatible upgrade or aftermarket records rather than forcing serialized tractor lifecycle. Brand/product configuration and prices are illustrative, not official catalogs. Maintain a small explicit synthetic upgrade purchase event table if needed for labels.

## Generation sequence
1. Freeze configuration, dates, seeded independent RNG streams. Define territories, dealer capacity/brands and farms with crop, acres and geographic alignment. Use public observations when actually available, but generator must run without network with a separately labeled synthetic macro scenario.
2. Generate product mix, opening stock and legacy installed fleet (pre-2022 equipment). Preserve ownership and units in exactly one location/status at any instant.
3. For each month/week simulate demand intensity from seasonality, market conditions, region/product/customer effects, latent dealer performance, shocks and noise. Generate targets from information known before each target period, not realized future sales. Generate wholesale receipts separately with supply/planning lag, constrained stock and serial IDs.
4. Generate CRM creation/stage events, retail purchases from available stock and customer propensity. Retail removes the exact serial from stock and opens ownership interval; service/parts occur only after ownership starts; generate legacy service history as applicable. Generate simulated upgrades, churn/reactivation and replacement outcomes with noise; avoid using latent probabilities or future outcomes as model features.
5. Inventory snapshots are derived from movement history at week-end, not independently sampled. Reconcile opening + receipts - retail + net transfers + adjustments = closing per dealer/product/period. Track age from receipt (document whether transfers reset dealer-age versus original stock age). Do not sell unavailable units. Store transfer pair as one movement.
6. Save Parquet using vectorized/batched generation; avoid Python loops over individual snapshot rows where possible. Output generation manifest (seed, config hash, actual rows, date ranges, source kinds, elapsed time, byte size, checksums) and validation summary. Actual counts may diverge; never pad duplicates to reach volume. Target total around 1.8M plus additional event/ownership rows, not a hard upper bound.

## Public data acquisition policy
Start with actual cached FRED monthly rates (FEDFUNDS) and USDA crop price series where access permits; optional AEM industry monthly reports, ERS and drought data. Source manifest records title, URL, retrieval UTC date, observation coverage, units, geography, license/access notes, SHA256 and status. Never scrape restricted sources or substitute invented observations. No API keys printed. Historical as-of features require verified release/availability dates or conservative documented lag; if revised data lacks vintage history, flag and exclude from strict point-in-time model evaluation or use documented sensitivity run. National indicators stay national; no fabricated county share. Public market context can be displayed separately if not fit for ML. Keep generated macro variables separate from public observations.

## Gold feature definitions and labels
- dealer_month: dealer_id, as_of_month; past rolling retail units/revenue, YoY, historical attainment, quote conversion from resolved stages as of date, aged stock, stock units, floorplan exposure, known market values. Label: actual retail revenue over next 3 complete months below matching pre-planned retail target. Target window must be complete. Keep label columns physically distinct from features. Feature and outcome provenance recorded.
- demand_month: dealer or territory x product_family x month; retail units, lag 1/3/12, rolling averages ending before forecast origin, seasonal features, market information as known at origin. Forecast next 1-3 months and optionally 12 months. No future realized market variables unless supplied as explicit scenarios. Aggregate forecasts and units consistently.
- customer_asof: customer_id x as_of_month; installed fleet age, service recency, historical sales, stage history, compatibility. Distinct future outcomes for replacement, upgrade, aftermarket, win-back; horizon explicitly defined (e.g. 90 days, replacement 12 months if data sufficient). Missing/censored labels excluded from training. Never use current snapshot's eventual close date in past features.
- inventory_health: unit/dealer snapshot and aggregate stock counts, age, days to expiry; months of supply from matching unit-demand forecast or labeled proxy.
- opportunity_ranking: customer/dealer x type x as_of_date; probability only if validated model; heuristic score otherwise; potential deal value and overlap key.

## Validation gates
PK uniqueness; FK integrity; dates in expected range (legacy exceptions explicit); valid enums; nonnegative amounts and inventory; shipment date <= receipt <= retail; no duplicated new retail serial; valid ownership intervals and service dates; CRM transitions monotonic and only one terminal event; target planned before period; stock snapshots exactly match event-derived stock (sample plus aggregate reconciliation); no future data in features; raw vs derived counts reconcile; dev generation reproducible for same config, seed and sorted table content; actual row counts, sizes, elapsed time recorded. Fail closed on material integrity errors. Test at least one deliberate invalid record and one hand-calculated stock ledger. Do not claim model performance at this stage.
