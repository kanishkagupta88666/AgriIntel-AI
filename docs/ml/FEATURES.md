# Point-in-time features (schema v2). All data is SYNTHETIC.

Origin = month end. A row may use only what was known at the end of that day. Labels are built separately and only from complete windows.

## Dealer x origin (`models/features.py`, `pipelines/features/dealer.py`)
| Group | Columns | Visibility rule |
|---|---|---|
| Sales history | rev_1m/3m/6m/12m, units_3m/12m, rev_3m_last_year, yoy_3m, rev_next3_last_year | sale_date <= origin |
| Targets | attain_3m/6m/12m, target_next3m and ratios | planned_on <= origin |
| CRM pipeline | pipe_lead/quote/negotiation, pipe_value_usd, conv_12m | created_on and stage events <= origin |
| Close estimates (v2) | pipe_due_value_usd, pipe_due_count, pipe_overdue_share | latest revision with effective_date <= origin |
| Activity (v2) | activity_90d, demo_90d | activity_date in (origin-90d, origin] |
| Financing (v2) | fin_offers_90d, fin_offer_rate_90d, fin_share_12m | effective_on <= origin; offer `status` never read |
| Supply (v2) | alloc_next3m_units, alloc_over_units_3m, unfilled_order_units_180d | plans planned_on <= origin; fills counted only when filled_on <= origin; order `status` never read |
| Margin (v2) | gross_margin_12m | product cost in force at the sale date |
| Inventory | stock_units, aged_180/365, floorplan_60d, mos_proxy | latest snapshot <= origin |
| Aftermarket | service_labor_3m/12m, parts_net_3m/12m | transaction date <= origin |
| Static | capacity_units, tenure_years, brand_count, territory_id, size_band, month_of_origin | dealers opened <= origin |

## Territory x product family x target month (`pipelines/features/demand.py`)
Lags 0 to 2, means over 3/6/12 months, same month last year and its ratio, open pipeline units by the **quoted** product (`product_id`, the product finally sold, is never read) total and due in the target month, planned target units, allocation units, products launched by the origin, target month, horizon (1 to 3).

## Verification
`tests/ml/test_point_in_time_v2.py`: truncation invariance for both builders, scrambling `product_id`, financing status and order status changes nothing, close estimate is the one in force. Truncation invariance also passes on the seed-42 candidate (`artifacts/evaluation/ml/v2/evidence.json`).

## Customer, unit and opportunity rows (`pipelines/features/customer.py`)
Current ownership is start_date <= origin with no earlier end. A unit counts only once its product is launched (the approved data has fleet units older than their product's `launched_on`). Aftermarket: one row per owning customer. Replacement: per customer and owned family. PTx: per owned unit and launched, `compatible`, not-yet-bought upgrade. Conversion: per open opportunity, with stage, age, close estimate, activity and offers as of the origin. Truncation invariance: `tests/ml/test_operations.py`.
