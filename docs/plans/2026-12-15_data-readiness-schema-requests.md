# Schema and contract change requests from Agent 1 (for the lead / Copilot)

Agent 1 does not edit `validation/schema.py`, `contracts/` or `tests/independent_validation/`. The generator can produce each item below once the validator knows it. Each needs: table or column, grain, keys, temporal class (`validation/leakage.py`), and checks.

1. **G-01 `crm_activity`** (new): `activity_id` PK, `customer_id`, `dealer_id` FKs, `opportunity_id` nullable FK, `activity_date`, `activity_type` (visit, call, campaign, demo, service_contact), `outcome` nullable. Temporal class: observed on `activity_date`.
2. **CRM expected close and revisions** (new table `crm_close_estimate`): `opportunity_id` FK, `effective_date`, `expected_close_on`, one row per revision. Needed so slipping is visible and a past prediction date sees only the estimate in force then. Also `crm_opportunity.quoted_product_id` (original quote) next to the purchased product, so a product switch is distinguishable. Today the generator overwrites `product_id` at close.
3. **G-06 financing**: `retail_sale.finance_rate_pct`, `finance_term_months`, `finance_down_payment_usd` (null when `finance_flag` is false), or a `financing_offer` table keyed by opportunity.
4. **G-09 costs**: `product_cost` (product, effective_date, dealer_cost_usd) and `dealer_cost_assumption` (transport per mile, incentive budget by family and quarter); every value labelled synthetic assumption.
5. **G-17 allocation**: `allocation_window` (family, dealer, window start/end, allocated_units) and `dealer_order` (dealer, product, order_date, quantity, filled_on). Temporal class: plan for windows, observed for orders.
6. **G-15**: `product.launched_on` (nullable date).
7. **Customer-level fields for G-04, G-07** (no new table): `customer.crop_mix`, `customer.first_purchase_on` are not needed; the generator can derive them. No request.

Until these exist, those gaps stay open and no model that depends on them (engagement, financing, cost/margin, allocation) may be called ready.
