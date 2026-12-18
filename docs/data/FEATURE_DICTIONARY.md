# Feature dictionary (schema v2)

> **Synthetic data only.** Nothing here is AGCO or real-market performance. The 2026 test windows and seeds 7 and 2026 had been inspected before this study, so their results are not fresh unseen evidence. **ML Readiness Gate: NOT APPROVED** (independent review pending).

Every value is as known at the end of the origin day. Visibility rules and builders: [ml/FEATURES.md](../ml/FEATURES.md). Unlaunched products are invisible; `product_id` (the product finally sold) and final financing or order status are never read.

| feature | meaning | used by |
|---|---|---|
| acres | farm acres | aftermarket, replacement, ptx, winback |
| activity_90d | CRM activities, 90 days | risk, aftermarket, replacement, ptx, winback |
| age_days | opportunity age | conversion |
| age_years | unit age | ptx |
| aged_180 | units over 180 days | risk |
| aged_365 | units over 365 days | risk |
| alloc_next3m_units | planned allocation, next 3 months | risk |
| alloc_over_units_3m | allocation / recent sales | risk |
| attain_12m | 12 months | risk |
| attain_3m | revenue / target, 3 months | risk |
| attain_6m | 6 months | risk |
| brand_count | brands carried | risk |
| capacity_units | dealer capacity | risk |
| conv_12m | win rate of closed, 12 months | risk |
| crop_segment | main crop | aftermarket, replacement, ptx, winback |
| days_in_stage | days in current stage | conversion |
| days_since_parts | days since last parts line | aftermarket, replacement, ptx, winback |
| days_since_purchase | days since last purchase | aftermarket, replacement, ptx, winback |
| days_to_close_estimate | days to the close estimate in force | conversion |
| dealer_win_rate_12m | dealer win rate | conversion |
| demo_90d | demonstrations, 90 days | risk |
| engine_hours | unit hours | ptx |
| estimate_revisions | close-estimate revisions | conversion |
| family_open_quotes | open quotes for the family (quoted product) | replacement |
| family_units | units of the family | replacement |
| fin_offer_rate_90d | mean offered rate | risk |
| fin_offers_90d | financing offers, 90 days | risk |
| fin_share_12m | financed share of sales | risk |
| floorplan_60d | floor plan expiring in 60 days | risk |
| gross_margin_12m | retail minus cost in force | risk |
| has_financing_offer | offer made by origin (final status never read) | conversion |
| inactivity_ratio | silence / usual gap | winback |
| labor_12m | labour, 12 months | aftermarket, replacement, ptx, winback |
| max_hours | highest engine hours | replacement |
| median_gap_days | usual gap between visits | winback |
| month_of_origin | calendar month | risk |
| months_inactive | months since last transaction | winback |
| mos_proxy | stock / trailing monthly sales | risk |
| newest_age | newest, years | replacement |
| oldest_age | oldest unit, years | replacement |
| open_opps | open opportunities | aftermarket, replacement, ptx, winback |
| opp_activity_90d | activities on the opportunity, 90 days | conversion |
| opp_demo | demo held | conversion |
| parts_lines_12m | parts lines, 12 months | aftermarket, replacement, ptx, winback |
| parts_net_12m | 12 months | risk, aftermarket, replacement, ptx, winback |
| parts_net_3m | parts net, 3 months | risk |
| pipe_due_count | open count due | risk |
| pipe_due_value_usd | open value due within 3 months (estimate in force) | risk |
| pipe_lead | open leads | risk |
| pipe_negotiation | open negotiations | risk |
| pipe_overdue_share | share of open past their estimate | risk |
| pipe_quote | open quotes | risk |
| pipe_value_usd | open quoted value | risk |
| product_family | equipment family | conversion, replacement, ptx |
| quoted_value_usd | quoted value | conversion |
| rev_12m | last 12 months | risk |
| rev_1m | retail revenue, last month | risk |
| rev_3m | last 3 months | risk |
| rev_3m_last_year | same 3 months a year earlier | risk |
| rev_6m | last 6 months | risk |
| rev_next3_last_year | coming 3 calendar months, a year earlier | risk |
| seasonal_naive_attainment | last year's window / target | risk |
| service_12m | service visits, 12 months | aftermarket, replacement, ptx, winback |
| service_labor_12m | 12 months | risk |
| service_labor_3m | service labour, 3 months | risk |
| size_band | dealer size | risk |
| stage | current stage | conversion |
| state | US state | aftermarket, replacement, winback |
| stock_units | units in stock (latest snapshot) | risk |
| target_next3m | planned target for the window (planned by origin) | risk |
| target_next3m_over_rev12 | target size against annual revenue | risk |
| tenure_years | years open (dealer) or registered (customer) | risk, aftermarket, replacement, ptx, winback |
| territory_id | territory | risk |
| unfilled_order_units_180d | ordered, not filled by origin | risk |
| units_12m | retail units, 12 months | risk |
| units_3m | retail units, 3 months | risk |
| units_owned | units in current fleet | aftermarket, replacement, ptx, winback |
| upgrade_popularity | share of fleet with this upgrade | ptx |
| upgrade_product_id | upgrade | ptx |
| upgrades_bought | upgrades bought by origin | aftermarket, replacement, ptx, winback |
| value_36m_usd | spend, 36 months | winback |
| visits | transaction days to date | winback |
| visits_per_year | transaction days per year | winback |
| yoy_3m | 3-month year-on-year change | risk |

## Territory and family demand

| feature | meaning |
|---|---|
| lag_0 | units, origin month |
| lag_1 | one month before |
| lag_2 | two before |
| mean_3 | 3-month mean |
| mean_6 | 6-month mean |
| mean_12 | 12-month mean |
| same_month_last_year | target month a year earlier |
| same_month_ly_ratio | its ratio to that year's mean |
| pipe_due_units | open pipeline due in the target month |
| pipe_open_units | all open pipeline |
| target_units | planned target units |
| alloc_units | planned allocation |
| products_launched | products launched by origin |
| target_month | calendar month forecast |
| horizon | months ahead |
