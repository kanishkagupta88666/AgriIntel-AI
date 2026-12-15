"""validation.reconcile on the shared hand-built fixture: valid data reconciles; each tampering
breaks the identity it should."""
import pandas as pd

from validation.reconcile import reconcile


def run(t):
    return reconcile(t, "2022-01-01", "2022-02-28")


def test_valid_fixture_reconciles(tables):
    r = run(tables)
    assert r["passed"], r["identities"]
    assert r["wholesale"]["historical_receipts"] == 0  # U3 is opening stock without a shipment row here


def test_historical_receipt_is_split_from_in_period_wholesale(tables):
    from datetime import date
    from decimal import Decimal
    tables["wholesale_shipment"] = pd.concat([tables["wholesale_shipment"], pd.DataFrame([{
        "shipment_id": "S3", "unit_id": "U3", "dealer_id": "D2", "shipped_on": date(2021, 7, 10),
        "received_on": date(2021, 7, 15), "invoice_usd": Decimal("500000.00"), "floorplan_expiry_on": None}])],
        ignore_index=True)
    r = run(tables)
    assert r["passed"], r["identities"]
    assert r["wholesale"]["historical_receipts"] == 1
    assert r["wholesale"]["historical_receipts_usd"] == "500000.00"


def test_missing_retail_movement_breaks_unit_conservation(tables):
    mv = tables["inventory_movement"]
    tables["inventory_movement"] = mv[~((mv.event_type == "retail") & (mv.unit_id == "U1"))]
    r = run(tables)
    assert not r["identities"]["unit_conservation"]


def test_sale_without_ownership_breaks_identity(tables):
    own = tables["fleet_ownership"]
    tables["fleet_ownership"] = own[~((own.unit_id == "U1") & (own.acquisition_type == "new_retail"))]
    assert not run(tables)["identities"]["sale_opens_one_ownership"]


def test_second_open_interval_breaks_identity(tables):
    own = tables["fleet_ownership"]
    dup = own[own.unit_id == "U4"].assign(ownership_id="OW_DUP")
    tables["fleet_ownership"] = pd.concat([own, dup], ignore_index=True)
    assert not run(tables)["identities"]["one_open_interval_per_unit"]
