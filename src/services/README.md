# services: shared metric service

**Purpose.** One implementation of the business metrics in README section 9, called directly by the dashboard and wrapped by the MCP server ([C4](../../docs/architecture/INTERFACE_CONTRACTS.md)). All data is synthetic.

| File | Responsibility |
|---|---|
| `metrics.py` | `get_sales_metrics`, `get_dealer_performance`, `get_inventory_health`; `ScopeError`, `SnapshotUnavailable` |
| `predictions.py` | `predict_dealer_risk`, `rank_risks`, `explain_prediction` from immutable model folders |
| `commercial.py` | `rank_priorities` (actionable queue, priority-2.0: queue status then provisional expected shortfall; urgency and actionability shown, not multiplied), `explain_forecast`, `forecast_demand`, `compare_dealers`, `get_crm_stage_metrics` |
| `opportunities.py` | rankers, win-back, `explain_score` (stored or on demand, else `explanation_unavailable`), anomalies, trades, allocation, scenario; every ranked row carries its applicability status |
| `opportunities.py` | `list_scores`, `list_growth_opportunities`, `list_inactive_customers`, `list_anomalies`, `find_trade_candidates`, `review_allocation`, `get_market_summary`, `simulate_scenario` from the immutable opportunity bundle |
| `cache.py` | `QueryCache`: key includes function, scope, arguments, build ID, model IDs and metric version; bounded, TTL, invalidates on a new `active.json`, warming, hit/miss and p50/p95. Errors are never cached |

**Input.** The published snapshot, opened with `read_only=True`: `$AGRIINTEL_DATA_ROOT/gold/active.json` and `<build>/warehouse.duckdb`. Every call uses one build ID. Optional keyword `root=` overrides the data root (tests).
**Output.** `contracts.models.ToolResult`: typed `columns` with units, `rows`, derived-ID `evidence`, `warnings`.

| Function | Rows | Notes |
|---|---|---|
| `get_sales_metrics(scope, grain)` | One per month, quarter, year or one `total` | Retail units and revenue (net of discount), wholesale revenue (no historical receipts), target, attainment, `is_complete`. Default window: `history_start` to the last complete month. A future month shows its target and null sales and attainment |
| `get_dealer_performance(scope)` | One per dealer, worst attainment first, nulls last | Default window: last 3 complete months. `realized_gap_usd` = max(target − revenue, 0) so far, **not** the projected shortfall of C4 |
| `get_inventory_health(scope, aging_days=180, floorplan_days=30)` | One per dealer and family | Latest weekly snapshot on or before `as_of_date`. Aging uses total age. `months_of_supply` is a labelled proxy (trailing 3 months of retail units), null when there are none |

**Rules.** Sales after `as_of_date` and targets planned after it are invisible. Zero, missing or hp-band-level targets give null attainment plus a warning. Unknown IDs, an `as_of_date` beyond the snapshot, a period that is not whole months, or a quarter or year grain that is not aligned raise `ScopeError`. Targets exist per dealer and family, so an `hp_band` filter returns null targets. A target total sums the target rows that exist for the window, so a partly covered window is a lower target than a fully covered one; read `target_retail_usd` with its warnings.

**Verify**
```bash
.venv/bin/python -m pytest tests/services tests/gold -q
```
Hand-calculated fixtures (`tests/services/fixture_snapshot.py`, invented, never loaded by application code) cover each rule. Generated-data tests compare totals with SQL written directly over the Parquet files and wholesale revenue with `validation.checks.in_period_wholesale_usd`.
