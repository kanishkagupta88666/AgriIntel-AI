# Synthetic dataset schema v2

Status: approved contract handoff; generator implementation is owned by Claude. Existing v1 snapshots remain readable. No v2 snapshot is published or activated.

The v2 contract is backward compatible: new tables are optional and compatibility columns are not required in v1 snapshots. If a v2 table or compatibility column is present, the independent validator applies the rules below.

## Backward-compatible product availability

Table: `product`

Grain: one serialized or upgrade product.

| Field | Type | Nullability | Temporal availability | Rule |
|---|---|---|---|---|
| `launched_on` | date | nullable | visible only on or after the launch date | `null` means unknown, which is not promoted to an implied pre-history availability |

Schema migration: add column only when the producer has launch evidence. Existing snapshots without the column are retained and are not falsely labelled launch-aware.

## G-01 CRM activity

Table: `crm_activity`

Grain: one observed customer/dealer activity event.

PK: `activity_id`.

FKs: `customer_id -> customer.customer_id`, `dealer_id -> dealer.dealer_id`, nullable `opportunity_id -> crm_opportunity.opportunity_id`.

| Field | Type | Nullability |
|---|---|---|
| `activity_id` | string ID | not null |
| `customer_id` | string ID | not null |
| `dealer_id` | string ID | not null |
| `opportunity_id` | string ID | nullable |
| `activity_date` | date | not null |
| `activity_type` | enum | not null: visit, call, campaign, demo, service_contact |
| `outcome` | string | nullable |
| `outcome_status` | enum | not null: available, missing, not_applicable, unknown |

Temporal availability: observed on `activity_date`. Available outcomes require a value; missing, not-applicable and unknown outcomes require no value.

## G-05 CRM close estimates

Table: `crm_close_estimate`

Grain: one append-only revision of an opportunity close estimate.

PK: `estimate_id`. FK: `opportunity_id -> crm_opportunity.opportunity_id`.

| Field | Type | Nullability |
|---|---|---|
| `estimate_id` | string ID | not null |
| `opportunity_id` | string ID | not null |
| `effective_date` | date | not null |
| `expected_close_on` | date | nullable |
| `source_kind` | enum | not null: synthetic_assumption |

Rules: at most one revision per `(opportunity_id, effective_date)`; `effective_date` cannot precede opportunity creation; a non-null expected close cannot precede its effective date. Historical as-of visibility is the latest estimate whose `effective_date <= as_of`.

## G-05 Product substitution

Table: `crm_opportunity` compatibility column.

| Field | Type | Nullability | Meaning |
|---|---|---|---|
| `quoted_product_id` | string ID | nullable | original quoted product |

`product_id` remains the eventual/purchased product when an opportunity is won. Both fields are independent: a substitution is a difference, not a rewrite. Existing snapshots without `quoted_product_id` remain readable but do not support product-switch analysis.

## G-06 Financing

Offers are separate from executed terms.

Table: `financing_offer`

PK: `offer_id`. FKs: nullable opportunity, customer and dealer.

Fields: `offer_id`, `opportunity_id`, `customer_id`, `dealer_id`, `effective_on`, `expires_on`, `annual_rate_pct`, `term_months`, `down_payment_usd`, `status`, `source_kind`.

Units: `annual_rate_pct` is percent, `term_months` is integer months, `down_payment_usd` is DECIMAL(18,2).

Table: `retail_sale` compatibility columns.

Fields: `finance_offer_id`, `finance_rate_pct`, `finance_term_months`, `finance_down_payment_usd`, `finance_effective_on`.

Rules: executed terms are null for cash sales; an executed offer reference must resolve; term is positive; offer expiry cannot precede effectivity.

## G-09 Costs

Table: `product_cost`

PK: `cost_id`. FK: `product_id`.

Fields: `product_id`, `effective_date`, `manufacturer_cost_usd`, `dealer_cost_usd`, `source_kind`.

Manufacturer and dealer cost are distinct measures. At least one cost measure is required when the table is present. Both amounts use DECIMAL(18,2) and synthetic provenance.

Table: `dealer_cost_assumption`

PK: `assumption_id`. Optional dealer/family scope.

Fields: `dealer_id`, `product_family`, `effective_start`, `effective_end`, `cost_kind`, `amount_usd`, `unit`, `source_kind`.

`cost_kind` is `transport_per_mile`, `incentive_budget`, or `fixed_operating_cost`.

## G-17 Allocation and fulfillment

Table: `allocation_window`

PK: `window_id`. FKs: dealer and product family. `planned_on`, `window_start`, `window_end`, `planned_units`, `source_kind`.

This table contains planned quantities only. `planned_on <= window_start`, and `window_end >= window_start`.

Table: `dealer_order`

PK: `order_id`. FKs: dealer and product.

Fields: `order_date`, `quantity`, `filled_quantity`, `cancelled_quantity`, `status`, `filled_on`, `source_kind`.

`quantity >= filled_quantity + cancelled_quantity`. Partial, filled and cancelled states must agree with quantities. No cancellation or fulfillment is rewritten after its observed event.

## G-15 Backward compatibility and unknown launches

Unknown launch dates remain `null`; they are not interpreted as pre-history availability. V1 snapshots are compatibility-readable. V2 cold-start features must abstain or label until `launched_on` is known and no earlier than the origin.

## Shared contract migration

- Schema version: `data-contract-v2`.
- No v1 table is removed or repurposed.
- New tables and compatibility columns are optional in the validator.
- Temporal truncation rejects unclassified tables and truncates extension events by their availability date.
- A v1 snapshot must not gain support claims for a v2 capability merely by this contract change.

## Strict readiness gate

Legacy validation remains the default. A v2 candidate must declare `schema_version: data-contract-v2` in `manifest.json` and run:

```bash
.venv/bin/python -m validation.run \
  --data-dir /path/to/v2/build \
  --schema-version data-contract-v2 \
  --strict-v2 \
  --report /path/to/v2-validation.json
```

The strict gate fails a candidate if any mandatory v2 table is missing or empty, or if a mandatory capability field is absent or unpopulated. Missing the manifest declaration is itself a failure.
