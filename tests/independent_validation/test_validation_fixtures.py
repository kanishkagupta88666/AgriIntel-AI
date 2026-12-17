"""Positive and negative fixtures. Each negative case corrupts one fact of the hand-built
story and pins the exact set of failing checks (cascades reasoned by hand)."""
from datetime import date
from decimal import Decimal

import pandas as pd
import pytest

from validation.checks import failed, run_all


def run(t, age_basis="dealer"):
    return run_all(t, age_basis=age_basis)


def fail_set(t, **kw):
    return {r.check for r in failed(run(t, **kw))}


def setv(t, table, key_col, key, col, value):
    t[table] = t[table].copy()
    t[table].loc[t[table][key_col] == key, col] = value


def add_row(t, table, **values):
    t[table] = pd.concat([t[table], pd.DataFrame([values])], ignore_index=True)


def drop_rows(t, table, mask_fn):
    t[table] = t[table][~mask_fn(t[table])].reset_index(drop=True)


def test_valid_fixture_passes_every_check(tables):
    results = run(tables)
    assert failed(results) == []
    assert not [r for r in results if r.status == "warn"]
    assert {r.check for r in results if r.status == "skip"} == {
        "schema.table_present.market_observation", "schema.table_present.product_compatibility",
        "schema.table_present.upgrade_purchase", "schema.table_present.synthetic_macro_scenario",
        "schema.table_present.crm_activity", "schema.table_present.crm_close_estimate",
        "schema.table_present.financing_offer", "schema.table_present.product_cost",
        "schema.table_present.dealer_cost_assumption", "schema.table_present.allocation_window",
        "schema.table_present.dealer_order",
        "market.availability", "targets.horizon_coverage"}


def test_undeclared_age_basis_is_inferred_with_warning(tables):
    r = next(r for r in run(tables, age_basis=None) if r.check == "inventory.days_in_stock")
    assert r.status == "warn" and "'dealer'" in r.message


d = date.fromisoformat
LEDGER = {"inventory.ledger_matches_snapshot_counts", "inventory.ledger_matches_snapshot_totals"}

CASES = {
    # ---- schema / keys
    "missing_table": (lambda t: t.pop("territory"), {"schema.table_present.territory"}),
    "missing_column": (lambda t: t.__setitem__("dealer", t["dealer"].drop(columns="capacity_units")),
                       {"schema.columns.dealer"}),
    "null_mandatory": (lambda t: setv(t, "customer", "customer_id", "C2", "crop_segment", None),
                       {"schema.not_null.customer"}),
    "bad_enum": (lambda t: setv(t, "equipment_unit", "unit_id", "U2", "origin", "refurbished"),
                 {"schema.enum.equipment_unit"}),
    "float_money": (lambda t: t["retail_sale"].__setitem__(
        "retail_usd", t["retail_sale"].retail_usd.astype(float)), {"schema.type.retail_sale"}),
    "bad_fips": (lambda t: setv(t, "dealer", "dealer_id", "D1", "county_fips", "1915"),
                 {"schema.type.dealer"}),
    "negative_amount": (lambda t: setv(t, "parts_transaction", "parts_id", "PT2", "net_usd",
                                       Decimal("-5.00")), {"schema.nonneg.parts_transaction"}),
    "duplicate_pk": (lambda t: t.__setitem__("customer", pd.concat([t["customer"], t["customer"].iloc[[0]]])),
                     {"pk.unique.customer"}),
    "duplicate_composite_pk": (lambda t: t.__setitem__(
        "inventory_snapshot", pd.concat([t["inventory_snapshot"], t["inventory_snapshot"].iloc[[5]]])),
        {"pk.unique.inventory_snapshot"} | LEDGER),
    "orphan_fk": (lambda t: setv(t, "retail_sale", "sale_id", "R2", "customer_id", "C999"),
                  {"fk.retail_sale.customer_id->customer.customer_id", "lifecycle.retail_opens_ownership"}),
    # ---- dates
    "opportunity_before_history": (lambda t: setv(t, "crm_opportunity", "opportunity_id", "O3",
                                                  "created_on", d("2021-12-20")),
                                   {"dates.range.crm_opportunity.created_on"}),
    # ---- equipment lifecycle and transaction chronology
    "shipped_after_received": (lambda t: setv(t, "wholesale_shipment", "shipment_id", "S1", "shipped_on",
                                              d("2022-01-20")), {"lifecycle.shipment_chronology"}),
    "retail_before_receipt": (lambda t: setv(t, "retail_sale", "sale_id", "R1", "sale_date", d("2022-01-12")),
                              {"lifecycle.retail_after_receipt", "lifecycle.retail_opens_ownership",
                               "inventory.retail_movement_link", "crm.sale_links_won_opportunity"}),
    "duplicate_retail_serial": (lambda t: add_row(
        t, "retail_sale", sale_id="R3", unit_id="U1", dealer_id="D1", customer_id="C2",
        sale_date=d("2022-03-01"), retail_usd=Decimal("1.00"), discount_usd=Decimal("0.00"),
        finance_flag=False, opportunity_id=None),
        {"lifecycle.unique_retail_serial", "lifecycle.retail_opens_ownership",
         "lifecycle.no_ownership_before_retail", "inventory.retail_movement_link"}),
    "legacy_unit_sold_new": (lambda t: setv(t, "equipment_unit", "unit_id", "U1", "origin", "legacy_fleet"),
                             {"lifecycle.origin_consistency"}),
    "overlapping_ownership": (lambda t: add_row(
        t, "fleet_ownership", ownership_id="W4", unit_id="U4", customer_id="C1",
        start_date=d("2020-01-01"), end_date=None, acquisition_type="legacy"),
        {"lifecycle.ownership_intervals"}),
    "service_before_ownership": (lambda t: setv(t, "service_record", "service_id", "SV2", "service_date",
                                                d("2022-01-20")), {"lifecycle.service_within_ownership"}),
    "engine_hours_decrease": (lambda t: setv(t, "service_record", "service_id", "SV3", "engine_hours", 4000.0),
                              {"lifecycle.engine_hours_monotonic"}),
    "parts_customer_mismatch": (lambda t: setv(t, "parts_transaction", "parts_id", "PT1", "customer_id", "C1"),
                                {"lifecycle.parts_match_service", "lifecycle.parts_within_ownership"}),
    # ---- inventory accounting
    "sell_unit_not_in_stock": (lambda t: (setv(t, "retail_sale", "sale_id", "R2", "dealer_id", "D1"),
                                          setv(t, "inventory_movement", "movement_id", "M4", "from_dealer_id", "D1")),
                               {"inventory.unit_state_machine", "inventory.non_negative_ledger",
                                "inventory.ledger_matches_snapshot_counts"}),
    "transfer_from_wrong_dealer": (lambda t: (setv(t, "inventory_movement", "movement_id", "M6",
                                                   "from_dealer_id", "D2"),
                                              setv(t, "inventory_movement", "movement_id", "M6",
                                                   "to_dealer_id", "D1")),
                                   {"inventory.unit_state_machine", "inventory.snapshot_exact_match",
                                    "inventory.non_negative_ledger", "inventory.ledger_matches_snapshot_counts"}),
    "missing_snapshot_row": (lambda t: drop_rows(t, "inventory_snapshot", lambda s: (
        s.unit_id == "U2") & (s.snapshot_date == d("2022-02-13"))),
        {"inventory.snapshot_exact_match"} | LEDGER),
    "extra_snapshot_row": (lambda t: add_row(
        t, "inventory_snapshot", snapshot_date=d("2022-02-27"), unit_id="U1", dealer_id="D1",
        product_id="P1", days_in_stock=44, floorplan_expiry_on=d("2022-07-14")),
        {"inventory.snapshot_exact_match"} | LEDGER),
    "snapshot_wrong_product": (lambda t: t["inventory_snapshot"].__setitem__("product_id", t[
        "inventory_snapshot"].product_id.where(~((t["inventory_snapshot"].unit_id == "U2")
                                                 & (t["inventory_snapshot"].snapshot_date == d("2022-02-27"))), "P2")),
        {"inventory.snapshot_product_matches_unit", "inventory.ledger_matches_snapshot_counts"}),
    "missing_receipt_movement": (lambda t: drop_rows(t, "inventory_movement", lambda m: m.movement_id == "M5"),
                                 {"inventory.receipt_movement_link", "inventory.unit_state_machine",
                                  "inventory.snapshot_exact_match"} | LEDGER),
    "snapshot_week_missing": (lambda t: drop_rows(t, "inventory_snapshot",
                                                  lambda s: s.snapshot_date == d("2022-02-13")),
                              {"inventory.snapshot_weekly_grid"}),
    "first_snapshot_week_missing": (lambda t: drop_rows(t, "inventory_snapshot",
                                                        lambda s: s.snapshot_date == d("2022-01-02")),
                                    {"inventory.snapshot_grid_coverage"}),
    "days_in_stock_wrong_basis": (lambda t: t["inventory_snapshot"].__setitem__("days_in_stock", t[
        "inventory_snapshot"].days_in_stock.where(~((t["inventory_snapshot"].unit_id == "U5")
                                                    & (t["inventory_snapshot"].snapshot_date == d("2022-02-20"))), 23)),
        {"inventory.days_in_stock"}),
    "floorplan_mismatch": (lambda t: t["inventory_snapshot"].__setitem__("floorplan_expiry_on", t[
        "inventory_snapshot"].floorplan_expiry_on.where(t["inventory_snapshot"].unit_id != "U5", d("2022-08-01"))),
        {"inventory.snapshot_floorplan_matches_shipment"}),
    # ---- CRM
    "stage_regression": (lambda t: setv(t, "crm_stage_event", "stage_event_id", "E3", "stage", "lead"),
                         {"crm.stage_chronology"}),
    "second_terminal_event": (lambda t: add_row(t, "crm_stage_event", stage_event_id="E9", opportunity_id="O2",
                                                event_date=d("2022-02-02"), stage="won", sequence=4),
                              {"crm.stage_chronology"}),
    "sequence_gap": (lambda t: setv(t, "crm_stage_event", "stage_event_id", "E4", "sequence", 5),
                     {"crm.stage_chronology"}),
    "stage_before_created": (lambda t: setv(t, "crm_opportunity", "opportunity_id", "O1", "created_on",
                                            d("2022-01-05")), {"crm.stage_chronology"}),
    "sale_linked_to_lost_opportunity": (lambda t: setv(t, "retail_sale", "sale_id", "R2", "opportunity_id", "O2"),
                                        {"crm.sale_links_won_opportunity"}),
    # ---- targets
    "target_planned_in_period": (lambda t: t["sales_target"].__setitem__("planned_on", t["sales_target"].planned_on.where(
        t["sales_target"].month != d("2022-02-01"), d("2022-02-15"))), {"targets.planned_before_period"}),
    "target_month_not_first_day": (lambda t: t["sales_target"].__setitem__("month", t["sales_target"].month.where(
        t["sales_target"].month != d("2022-03-01"), d("2022-03-15"))), {"targets.month_is_first_day"}),
}


@pytest.mark.parametrize("name", list(CASES))
def test_negative_fixture_fails_exactly_expected_checks(tables, name):
    mutate, expected = CASES[name]
    mutate(tables)
    assert fail_set(tables) == expected


def test_undeclared_mixed_age_basis_fails(tables):
    CASES["days_in_stock_wrong_basis"][0](tables)
    assert "inventory.days_in_stock" in fail_set(tables, age_basis=None)


def test_structural_failure_skips_domain_checks(tables):
    CASES["float_money"][0](tables)
    results = run(tables)
    assert any(r.check == "domain_checks" and r.status == "skip" for r in results)
    assert not any(r.check.startswith(("inventory.", "lifecycle.", "crm.")) for r in results)
