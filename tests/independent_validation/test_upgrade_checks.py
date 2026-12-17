"""G-22: upgrade purchases were never loaded by the validator. Hand-built story on the shared
fixture: P9 is a precision upgrade compatible with P1 only. C3 has owned U4 (P1) since 2015 and
buys P9 for it on 2022-05-01."""
from datetime import date
from decimal import Decimal

import pandas as pd
import pytest

from validation.checks import failed, run_all


@pytest.fixture
def with_upgrade(tables):
    t = dict(tables)
    t["product"] = pd.concat([t["product"], pd.DataFrame([{
        "product_id": "P9", "brand": "Synthetic Precision", "product_family": "precision_upgrade",
        "hp_band": "na", "horsepower": None, "simulated_list_price_usd": Decimal("9500.00")}])], ignore_index=True)
    t["product_compatibility"] = pd.DataFrame({
        "base_product_id": ["P1", "P2"], "upgrade_product_id": ["P9", "P9"],
        "status": ["compatible", "incompatible"], "evidence_id": ["SYN-1", "SYN-2"],
        "source_kind": ["synthetic_rule"] * 2})
    t["upgrade_purchase"] = pd.DataFrame({
        "upgrade_id": ["UP1"], "customer_id": ["C3"], "dealer_id": ["D1"], "unit_id": ["U4"],
        "upgrade_product_id": ["P9"], "purchase_date": [date(2022, 5, 1)], "net_usd": [Decimal("9000.00")]})
    return t


def fails(t):
    return {r.check for r in failed(run_all(t, age_basis="dealer"))}


def test_valid_upgrade_passes(with_upgrade):
    assert fails(with_upgrade) == set()


def test_upgrade_by_non_owner_fails(with_upgrade):
    with_upgrade["upgrade_purchase"].loc[0, "customer_id"] = "C1"
    assert "lifecycle.upgrade_within_ownership" in fails(with_upgrade)


def test_incompatible_upgrade_fails(with_upgrade):
    up = with_upgrade["upgrade_purchase"]
    up.loc[0, ["customer_id", "unit_id", "purchase_date"]] = ["C2", "U3", date(2022, 3, 1)]
    assert fails(with_upgrade) == {"lifecycle.upgrade_compatible"}


def test_upgrade_before_history_fails(with_upgrade):
    with_upgrade["upgrade_purchase"].loc[0, "purchase_date"] = date(2021, 6, 1)
    assert "dates.range.upgrade_purchase.purchase_date" in fails(with_upgrade)
