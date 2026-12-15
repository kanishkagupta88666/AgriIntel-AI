"""Declarative schema derived independently from docs/DATA_CONTRACTS.md (v1).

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
# Order applied to same-day movements of one unit. ASSUMPTION until the generator
# publishes an explicit intra-day sequence (interface requirement R6).
MOVEMENT_RANK = {"opening": 0, "receipt": 1, "transfer": 2, "adjustment": 3, "retail": 4}

ID, STR, DATE, MONEY, INT = Col("id"), Col("str"), Col("date"), Col("money"), Col("int")
NULL_ID, NULL_DATE = Col("id", nullable=True), Col("date", nullable=True)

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
         "horsepower": Col("num", nullable=True, nonneg=True), "simulated_list_price_usd": MONEY},
        ("product_id",)),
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
         "opportunity_id": NULL_ID},
        ("sale_id",),
        (("unit_id", "equipment_unit", "unit_id"), ("dealer_id", "dealer", "dealer_id"),
         ("customer_id", "customer", "customer_id"),
         ("opportunity_id", "crm_opportunity", "opportunity_id"))),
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
         "created_on": DATE, "quoted_value_usd": MONEY},
        ("opportunity_id",),
        (("customer_id", "customer", "customer_id"), ("dealer_id", "dealer", "dealer_id"),
         ("product_id", "product", "product_id"))),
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
}
