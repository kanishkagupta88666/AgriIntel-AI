"""Ruling C0.1 (docs/architecture/INTERFACE_CONTRACTS.md): opening stock keeps its pre-history shipment row.

The historical receipt supplies the true acquisition date. It must never act as an in-period
receipt or as in-period wholesale revenue. Hand-built story: U3 was received by D2 on 2021-07-15
for 500,000.00 (shipment S3) and entered the opening balance on 2022-01-01 (movement M0).
"""
from datetime import date
from decimal import Decimal

import pandas as pd
import pytest

from validation.checks import failed, in_period_wholesale_usd, run_all

d = date.fromisoformat


def fail_set(t, basis="original"):
    return {r.check for r in failed(run_all(t, age_basis=basis))}


def setv(t, table, key_col, key, col, value):
    t[table] = t[table].copy()
    t[table].loc[t[table][key_col] == key, col] = value


def add_row(t, table, **values):
    t[table] = pd.concat([t[table], pd.DataFrame([values])], ignore_index=True)


def add_historical_receipt(t, received="2021-07-15"):
    add_row(t, "wholesale_shipment", shipment_id="S3", unit_id="U3", dealer_id="D2",
            shipped_on=d("2021-07-10"), received_on=d(received), invoice_usd=Decimal("500000.00"),
            floorplan_expiry_on=None)
    setv(t, "inventory_movement", "movement_id", "M0", "source_event_id", "S3")
    s = t["inventory_snapshot"] = t["inventory_snapshot"].copy()
    u3 = s.unit_id == "U3"
    s.loc[u3, "days_in_stock"] = [(x - d(received)).days for x in s.snapshot_date[u3]]
    s.loc[u3, "days_at_dealer"] = s.loc[u3, "days_in_stock"]  # D2 has held it since the receipt
    # U5 was transferred on 2022-02-15; the 'original' basis does not reset its age.
    u5 = s.unit_id == "U5"
    s.loc[u5, "days_in_stock"] = [(x - d("2022-01-28")).days for x in s.snapshot_date[u5]]


@pytest.fixture
def hist(tables):
    add_historical_receipt(tables)
    return tables


def test_opening_stock_may_keep_its_pre_history_shipment(hist):
    assert fail_set(hist) == set()


def test_new_unit_may_not_be_received_before_history(hist):
    setv(hist, "wholesale_shipment", "shipment_id", "S1", "received_on", d("2021-12-20"))
    assert "dates.range.wholesale_shipment.received_on" in fail_set(hist)


def test_opening_stock_may_not_be_received_inside_history(tables):
    add_historical_receipt(tables, received="2022-01-01")
    assert fail_set(tables) == {"dates.range.wholesale_shipment.received_on",
                                "inventory.receipt_movement_link"}


def test_opening_stock_may_not_have_two_shipments(hist):
    add_row(hist, "wholesale_shipment", shipment_id="S3B", unit_id="U3", dealer_id="D2",
            shipped_on=d("2021-07-10"), received_on=d("2021-07-15"),
            invoice_usd=Decimal("500000.00"), floorplan_expiry_on=None)
    assert "lifecycle.origin_consistency" in fail_set(hist)


def test_historical_receipt_booked_as_in_period_receipt_is_double_counting(hist):
    add_row(hist, "inventory_movement", movement_id="M9", unit_id="U3", event_date=d("2022-01-03"),
            event_type="receipt", from_dealer_id=None, to_dealer_id="D2", source_event_id="S3")
    assert {"inventory.receipt_movement_link", "inventory.unit_state_machine",
            "inventory.ledger_matches_snapshot_counts"} <= fail_set(hist)


def test_opening_movement_must_reference_its_historical_receipt(hist):
    setv(hist, "inventory_movement", "movement_id", "M0", "source_event_id", "S1")
    assert "inventory.opening_movement_link" in fail_set(hist)


def test_historical_receipt_must_be_at_the_opening_dealer(hist):
    setv(hist, "wholesale_shipment", "shipment_id", "S3", "dealer_id", "D1")
    assert fail_set(hist) == {"inventory.opening_movement_link"}


@pytest.mark.parametrize("basis", ["original", None])
def test_age_must_count_from_the_acquisition_date_not_the_opening_event(hist, basis):
    s = hist["inventory_snapshot"]
    u3 = s.unit_id == "U3"
    s.loc[u3, "days_in_stock"] = [(x - d("2022-01-01")).days for x in s.snapshot_date[u3]]
    assert fail_set(hist, basis) == {"inventory.days_in_stock"}


def test_in_period_wholesale_revenue_excludes_historical_receipts(hist):
    # S1 400,000 + S2 400,000 + S5 405,000; the 500,000 historical receipt S3 is excluded.
    assert in_period_wholesale_usd(hist, "2022-01-01", "2026-10-31") == Decimal("1205000.00")
