# Schema and contract change requests from Agent 1 (for the lead / Copilot)

Agent 1 does not edit `validation/schema.py`, `contracts/` or `tests/independent_validation/`. The generator can produce each item below once the validator knows it.

1. `crm_activity`
2. `crm_close_estimate` and `crm_opportunity.quoted_product_id`
3. `financing_offer` and executed financing fields on `retail_sale`
4. `product_cost` and `dealer_cost_assumption`
5. `allocation_window` and `dealer_order`
6. `product.launched_on`
7. Customer purchase-cycle fields remain a generator implementation task only after separate approval.

The implemented contract is documented in [DATA_SCHEMA_V2.md](../../data/DATA_SCHEMA_V2.md).
