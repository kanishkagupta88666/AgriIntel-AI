"""Independent G-01/G-05/G-06/G-09/G-15/G-17 schema contract tests."""
from datetime import date
from decimal import Decimal

import pandas as pd

from validation.checks import failed, run_all


def with_extensions(t):
    t = {k: v.copy() for k, v in t.items()}
    t["crm_activity"] = pd.DataFrame([{
        "activity_id": "A1", "customer_id": "C1", "dealer_id": "D1",
        "opportunity_id": "O1", "activity_date": date(2022, 2, 1),
        "activity_type": "demo", "outcome": "interested",
        "outcome_status": "available",
    }])
    t["crm_close_estimate"] = pd.DataFrame([{
        "estimate_id": "CE1", "opportunity_id": "O1",
        "effective_date": date(2022, 2, 1), "expected_close_on": date(2022, 3, 31),
        "source_kind": "synthetic_assumption",
    }])
    t["crm_opportunity"]["quoted_product_id"] = "P1"
    t["retail_sale"]["finance_offer_id"] = None
    t["retail_sale"]["finance_rate_pct"] = None
    t["retail_sale"]["finance_term_months"] = None
    t["retail_sale"]["finance_down_payment_usd"] = None
    t["retail_sale"]["finance_effective_on"] = None
    financed = t["retail_sale"]["finance_flag"].fillna(False)
    t["retail_sale"].loc[financed, "finance_offer_id"] = "F1"
    t["retail_sale"].loc[financed, "finance_rate_pct"] = 5.25
    t["retail_sale"].loc[financed, "finance_term_months"] = 36
    t["retail_sale"]["finance_term_months"] = t["retail_sale"]["finance_term_months"].astype("Int64")
    t["retail_sale"].loc[financed, "finance_down_payment_usd"] = Decimal("1000.00")
    t["retail_sale"].loc[financed, "finance_effective_on"] = date(2022, 2, 8)
    t["product"]["launched_on"] = None
    t["product"].loc[t["product"]["product_id"] == "P1", "launched_on"] = date(2020, 1, 1)
    t["financing_offer"] = pd.DataFrame([{
        "offer_id": "F1", "opportunity_id": "O1", "customer_id": "C1", "dealer_id": "D1",
        "effective_on": date(2022, 1, 1), "expires_on": date(2022, 4, 1),
        "annual_rate_pct": 5.25, "term_months": 36,
        "down_payment_usd": Decimal("1000.00"), "status": "offered",
        "source_kind": "synthetic_assumption",
    }])
    t["product_cost"] = pd.DataFrame([{
        "cost_id": "PC1", "product_id": "P1", "effective_date": date(2022, 1, 1),
        "manufacturer_cost_usd": Decimal("100.00"), "dealer_cost_usd": Decimal("120.00"),
        "source_kind": "synthetic_assumption",
    }])
    t["dealer_cost_assumption"] = pd.DataFrame([{
        "assumption_id": "DC1", "dealer_id": "D1", "product_family": "tractor_high_hp",
        "effective_start": date(2022, 1, 1), "effective_end": date(2026, 10, 31),
        "cost_kind": "transport_per_mile", "amount_usd": Decimal("2.50"), "unit": "mile",
        "source_kind": "synthetic_assumption",
    }])
    t["allocation_window"] = pd.DataFrame([{
        "window_id": "AW1", "dealer_id": "D1", "product_family": "tractor_high_hp",
        "planned_on": date(2022, 1, 1), "window_start": date(2022, 2, 1),
        "window_end": date(2022, 2, 28), "planned_units": 4,
        "source_kind": "synthetic_assumption",
    }])
    t["dealer_order"] = pd.DataFrame([{
        "order_id": "DO1", "dealer_id": "D1", "product_id": "P1",
        "order_date": date(2022, 1, 15), "quantity": 4,
        "filled_quantity": 3, "cancelled_quantity": 1, "status": "partial",
        "filled_on": date(2022, 2, 10), "source_kind": "synthetic_assumption",
    }])
    return t


def test_readiness_extension_fixture_passes(tables):
    assert failed(run_all(with_extensions(tables))) == []


def test_available_activity_cannot_be_missing(tables):
    t = with_extensions(tables)
    t["crm_activity"].loc[:, "outcome"] = None
    assert "crm.activity_available_outcome" in {r.check for r in failed(run_all(t))}


def test_close_revision_must_follow_effective_date(tables):
    t = with_extensions(tables)
    t["crm_close_estimate"].loc[:, "expected_close_on"] = date(2022, 1, 1)
    assert "crm.close_estimate_date" in {r.check for r in failed(run_all(t))}


def test_cash_sale_cannot_carry_financing_terms(tables):
    t = with_extensions(tables)
    t["retail_sale"].loc[:, "finance_rate_pct"] = 4.0
    assert "financing.cash_sale_has_no_terms" in {r.check for r in failed(run_all(t))}


def test_old_snapshot_extensions_remain_optional(tables):
    results = run_all(tables)
    names = {r.check for r in results if r.status == "skip"}
    assert "schema.table_present.crm_activity" in names
    assert "schema.table_present.crm_close_estimate" in names


def test_strict_v2_rejects_legacy_snapshot(tables):
    results = run_all(tables, strict_v2=True, manifest_schema_version="v1")
    assert "readiness.v2.schema_version" in {r.check for r in failed(results)}


def test_strict_v2_accepts_complete_extension_fixture(tables):
    results = run_all(with_extensions(tables), strict_v2=True,
                      manifest_schema_version="data-contract-v2")
    assert not [r for r in failed(results) if r.check.startswith("readiness.v2.")]


def test_nullable_integer_accepts_null_and_whole_values(tables):
    t = with_extensions(tables)
    t["retail_sale"]["finance_term_months"] = pd.array([36, None], dtype="Int64")
    names = {r.check for r in failed(run_all(t))}
    assert "schema.type.retail_sale" not in names


def test_nullable_integer_accepts_whole_float_with_nulls(tables):
    t = with_extensions(tables)
    t["retail_sale"]["finance_term_months"] = pd.array([36.0, None], dtype="Float64")
    names = {r.check for r in failed(run_all(t))}
    assert "schema.type.retail_sale" not in names


def test_nullable_integer_rejects_fractional_values(tables):
    t = with_extensions(tables)
    t["retail_sale"]["finance_term_months"] = pd.array([36.5, None], dtype="Float64")
    names = {r.check for r in failed(run_all(t))}
    assert "schema.type.retail_sale" in names
