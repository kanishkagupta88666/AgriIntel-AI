"""Declarative schema derived independently from docs/data/DATA_CONTRACTS.md (v1).

Enumerations marked ASSUMPTION are not fixed by the contract; see
docs/ml/AGENT1_INTERFACE_REQUIREMENTS.md.
"""
from dataclasses import dataclass, field

HISTORY_START = "2022-01-01"
HISTORY_END = "2026-10-31"


@dataclass(frozen=True)
class Col:
    kind: str  # id | str | fips | date | money | int | num | bool
    nullable: bool = False
    enum: tuple | None = None
    nonneg: bool = False  # money and int are always checked non-negative


@dataclass(frozen=True)
class Table:
    columns: dict
    pk: tuple
    fks: tuple = ()  # (column, ref_table, ref_column)
    optional: bool = False
    compatibility_columns: tuple = ()


FORECAST_HORIZON_MONTHS = 3  # contract minimum; a manifest may declare more, never less
# Simulation-quality ASSUMPTION (ruling C0.3), not an AGCO rule or a measured industry figure: at most
# this share of units retailed after a transfer may sell on the transfer day. It leaves room for transfers
# that fill a waiting order while requiring that most transferred stock is held first. Override only
# from the command line (--max-same-day-transfer-share), never from the producer's manifest.
MAX_SAME_DAY_TRANSFER_SALES = 0.25

ORIGINS = ("opening_stock", "new", "legacy_fleet")
MOVEMENT_TYPES = ("opening", "receipt", "retail", "transfer", "adjustment")
STAGES = ("lead", "quote", "negotiation", "won", "lost")
STAGE_RANK = {"lead": 0, "quote": 1, "negotiation": 2, "won": 3, "lost": 3}
TERMINAL_STAGES = ("won", "lost")
COMPATIBILITY_STATUS = ("compatible", "incompatible", "unknown")  # ASSUMPTION
ACTIVITY_TYPES = ("visit", "call", "campaign", "demo", "service_contact")  # ASSUMPTION
OUTCOME_STATUS = ("available", "missing", "not_applicable", "unknown")
FINANCING_OFFER_STATUS = ("offered", "accepted", "declined", "expired")
COST_KINDS = ("transport_per_mile", "incentive_budget", "fixed_operating_cost")
ORDER_STATUS = ("submitted", "partial", "filled", "cancelled")
# Order applied to same-day movements of one unit. ASSUMPTION until the generator
# publishes an explicit intra-day sequence (interface requirement R6).
MOVEMENT_RANK = {"opening": 0, "receipt": 1, "transfer": 2, "adjustment": 3, "retail": 4}

ID, STR, DATE, MONEY, INT = Col("id"), Col("str"), Col("date"), Col("money"), Col("int")
NULL_ID, NULL_DATE, NULL_STR = Col("id", nullable=True), Col("date", nullable=True), Col("str", nullable=True)

TABLES: dict[str, Table] = {
    "territory": Table({"territory_id": ID, "name": STR}, ("territory_id",)),
    "dealer": Table(
        {"dealer_id": ID, "territory_id": ID, "state": STR, "county_fips": Col("fips"),
         "capacity_units": INT, "size_band": STR, "opened_on": DATE},
        ("dealer_id",), (("territory_id", "territory", "territory_id"),)),
    "dealer_brand": Table({"dealer_id": ID, "brand": STR}, ("dealer_id", "brand"),
                          (("dealer_id", "dealer", "dealer_id"),)),
    "customer": Table(
        {"customer_id": ID, "home_dealer_id": ID, "county_fips": Col("fips"), "state": STR,
         "crop_segment": STR, "acres": Col("num", nonneg=True), "registered_on": DATE},
        ("customer_id",), (("home_dealer_id", "dealer", "dealer_id"),)),
    "product": Table(
        {"product_id": ID, "brand": STR, "product_family": STR, "hp_band": STR,
         "horsepower": Col("num", nullable=True, nonneg=True), "simulated_list_price_usd": MONEY,
         "launched_on": Col("date", nullable=True)},
        ("product_id",), compatibility_columns=("launched_on",)),
    "equipment_unit": Table(
        {"unit_id": ID, "product_id": ID, "manufactured_on": DATE, "origin": Col("str", enum=ORIGINS)},
        ("unit_id",), (("product_id", "product", "product_id"),)),
    "fleet_ownership": Table(
        {"ownership_id": ID, "unit_id": ID, "customer_id": ID, "start_date": DATE,
         "end_date": NULL_DATE, "acquisition_type": STR},
        ("ownership_id",),
        (("unit_id", "equipment_unit", "unit_id"), ("customer_id", "customer", "customer_id"))),
    "wholesale_shipment": Table(
        {"shipment_id": ID, "unit_id": ID, "dealer_id": ID, "shipped_on": DATE, "received_on": DATE,
         "invoice_usd": MONEY, "floorplan_expiry_on": NULL_DATE},
        ("shipment_id",),
        (("unit_id", "equipment_unit", "unit_id"), ("dealer_id", "dealer", "dealer_id"))),
    "retail_sale": Table(
        {"sale_id": ID, "unit_id": ID, "dealer_id": ID, "customer_id": ID, "sale_date": DATE,
         "retail_usd": MONEY, "discount_usd": MONEY, "finance_flag": Col("bool"),
         "opportunity_id": NULL_ID, "finance_offer_id": NULL_ID,
         "finance_rate_pct": Col("num", nullable=True, nonneg=True),
         "finance_term_months": Col("int", nullable=True, nonneg=True),
         "finance_down_payment_usd": Col("money", nullable=True, nonneg=True),
         "finance_effective_on": Col("date", nullable=True)},
        ("sale_id",),
        (("unit_id", "equipment_unit", "unit_id"), ("dealer_id", "dealer", "dealer_id"),
         ("customer_id", "customer", "customer_id"),
         ("opportunity_id", "crm_opportunity", "opportunity_id"),
         ("finance_offer_id", "financing_offer", "offer_id")),
        compatibility_columns=("finance_offer_id", "finance_rate_pct", "finance_term_months",
                               "finance_down_payment_usd", "finance_effective_on")),
    "inventory_movement": Table(
        {"movement_id": ID, "unit_id": ID, "event_date": DATE,
         "event_type": Col("str", enum=MOVEMENT_TYPES), "from_dealer_id": NULL_ID,
         "to_dealer_id": NULL_ID, "source_event_id": STR},
        ("movement_id",),
        (("unit_id", "equipment_unit", "unit_id"), ("from_dealer_id", "dealer", "dealer_id"),
         ("to_dealer_id", "dealer", "dealer_id"))),
    "inventory_snapshot": Table(
        {"snapshot_date": DATE, "unit_id": ID, "dealer_id": ID, "product_id": ID,
         "days_in_stock": INT, "floorplan_expiry_on": NULL_DATE},
        ("snapshot_date", "unit_id"),
        (("unit_id", "equipment_unit", "unit_id"), ("dealer_id", "dealer", "dealer_id"),
         ("product_id", "product", "product_id"))),
    "crm_opportunity": Table(
        {"opportunity_id": ID, "customer_id": ID, "dealer_id": ID, "product_id": ID,
         "created_on": DATE, "quoted_value_usd": MONEY,
         "quoted_product_id": NULL_ID},
        ("opportunity_id",),
        (("customer_id", "customer", "customer_id"), ("dealer_id", "dealer", "dealer_id"),
         ("product_id", "product", "product_id"), ("quoted_product_id", "product", "product_id")),
        compatibility_columns=("quoted_product_id",)),
    "crm_stage_event": Table(
        {"stage_event_id": ID, "opportunity_id": ID, "event_date": DATE,
         "stage": Col("str", enum=STAGES), "sequence": INT},
        ("stage_event_id",), (("opportunity_id", "crm_opportunity", "opportunity_id"),)),
    "service_record": Table(
        {"service_id": ID, "unit_id": ID, "customer_id": ID, "dealer_id": ID, "service_date": DATE,
         "engine_hours": Col("num", nullable=True, nonneg=True), "service_type": STR,
         "labor_usd": MONEY},
        ("service_id",),
        (("unit_id", "equipment_unit", "unit_id"), ("customer_id", "customer", "customer_id"),
         ("dealer_id", "dealer", "dealer_id"))),
    "parts_transaction": Table(
        {"parts_id": ID, "service_id": NULL_ID, "customer_id": ID, "dealer_id": ID,
         "unit_id": NULL_ID, "transaction_date": DATE, "category": STR, "quantity": INT,
         "net_usd": MONEY},
        ("parts_id",),
        (("service_id", "service_record", "service_id"), ("customer_id", "customer", "customer_id"),
         ("dealer_id", "dealer", "dealer_id"), ("unit_id", "equipment_unit", "unit_id"))),
    "sales_target": Table(
        {"dealer_id": ID, "product_family": STR, "month": DATE, "target_retail_usd": MONEY,
         "target_retail_units": INT, "planned_on": DATE},
        ("dealer_id", "product_family", "month"),
        (("dealer_id", "dealer", "dealer_id"), ("product_family", "product", "product_family"))),
    "market_observation": Table(
        {"observation_id": ID, "source_id": STR, "series_id": STR, "geography_type": STR,
         "geography_id": STR, "period_start": DATE, "period_end": DATE,
         "available_on": NULL_DATE, "value": Col("num"), "unit": STR, "vintage_id": STR,
         "source_url": STR},
        ("observation_id",), optional=True),
    "product_compatibility": Table(
        {"base_product_id": ID, "upgrade_product_id": ID,
         "status": Col("str", enum=COMPATIBILITY_STATUS), "evidence_id": STR, "source_kind": STR},
        ("base_product_id", "upgrade_product_id"),
        (("base_product_id", "product", "product_id"), ("upgrade_product_id", "product", "product_id")),
        optional=True),
    # Added 2026-12-15 (audit G-22): both tables are in every synthetic build but were never loaded,
    # so no check covered them. Optional only so that older hand-built fixtures still load.
    "upgrade_purchase": Table(
        {"upgrade_id": ID, "customer_id": ID, "dealer_id": ID, "unit_id": ID, "upgrade_product_id": ID,
         "purchase_date": DATE, "net_usd": MONEY},
        ("upgrade_id",),
        (("customer_id", "customer", "customer_id"), ("dealer_id", "dealer", "dealer_id"),
         ("unit_id", "equipment_unit", "unit_id"), ("upgrade_product_id", "product", "product_id")),
        optional=True),
    "synthetic_macro_scenario": Table(
        {"month": DATE, "series_id": STR, "value": Col("num"), "unit": STR,
         "source_kind": Col("str", enum=("synthetic_scenario",))},
        ("month", "series_id"), optional=True),
    # G-01: customer/dealer engagement observations. Optional for backward compatibility.
    "crm_activity": Table(
        {"activity_id": ID, "customer_id": ID, "dealer_id": ID,
         "opportunity_id": NULL_ID, "activity_date": DATE,
         "activity_type": Col("str", enum=ACTIVITY_TYPES),
         "outcome": Col("str", nullable=True),
         "outcome_status": Col("str", enum=OUTCOME_STATUS)},
        ("activity_id",),
        (("customer_id", "customer", "customer_id"), ("dealer_id", "dealer", "dealer_id"),
         ("opportunity_id", "crm_opportunity", "opportunity_id")),
        optional=True),
    # G-05: append-only, effective-dated opportunity close estimates.
    "crm_close_estimate": Table(
        {"estimate_id": ID, "opportunity_id": ID, "effective_date": DATE,
         "expected_close_on": NULL_DATE, "source_kind": Col("str", enum=("synthetic_assumption",))},
        ("estimate_id",),
        (("opportunity_id", "crm_opportunity", "opportunity_id"),),
        optional=True),
    # G-06: financing offers are distinct from executed financing terms on retail_sale.
    "financing_offer": Table(
        {"offer_id": ID, "opportunity_id": NULL_ID, "customer_id": ID, "dealer_id": ID,
         "effective_on": DATE, "expires_on": NULL_DATE, "annual_rate_pct": Col("num", nonneg=True),
         "term_months": INT, "down_payment_usd": Col("money", nullable=True, nonneg=True),
         "status": Col("str", enum=FINANCING_OFFER_STATUS),
         "source_kind": Col("str", enum=("synthetic_assumption",))},
        ("offer_id",),
        (("opportunity_id", "crm_opportunity", "opportunity_id"),
         ("customer_id", "customer", "customer_id"), ("dealer_id", "dealer", "dealer_id")),
        optional=True),
    # G-09: manufacturer cost and dealer operating assumptions are separate financial measures.
    "product_cost": Table(
        {"cost_id": ID, "product_id": ID, "effective_date": DATE,
         "manufacturer_cost_usd": Col("money", nullable=True, nonneg=True),
         "dealer_cost_usd": Col("money", nullable=True, nonneg=True),
         "source_kind": Col("str", enum=("synthetic_assumption",))},
        ("cost_id",),
        (("product_id", "product", "product_id"),),
        optional=True),
    "dealer_cost_assumption": Table(
        {"assumption_id": ID, "dealer_id": NULL_ID, "product_family": NULL_STR,
         "effective_start": DATE, "effective_end": NULL_DATE,
         "cost_kind": Col("str", enum=COST_KINDS),
         "amount_usd": MONEY, "unit": STR,
         "source_kind": Col("str", enum=("synthetic_assumption",))},
        ("assumption_id",),
        (("dealer_id", "dealer", "dealer_id"),),
        optional=True),
    # G-17: allocations are plans; dealer orders and fulfillment are observed events.
    "allocation_window": Table(
        {"window_id": ID, "dealer_id": ID, "product_family": STR,
         "planned_on": DATE, "window_start": DATE, "window_end": DATE,
         "planned_units": INT, "source_kind": Col("str", enum=("synthetic_assumption",))},
        ("window_id",),
        (("dealer_id", "dealer", "dealer_id"), ("product_family", "product", "product_family")),
        optional=True),
    "dealer_order": Table(
        {"order_id": ID, "dealer_id": ID, "product_id": ID, "order_date": DATE,
         "quantity": INT, "filled_quantity": INT, "cancelled_quantity": INT,
         "status": Col("str", enum=ORDER_STATUS), "filled_on": NULL_DATE,
         "source_kind": Col("str", enum=("synthetic_assumption",))},
        ("order_id",),
        (("dealer_id", "dealer", "dealer_id"), ("product_id", "product", "product_id")),
        optional=True),
}
