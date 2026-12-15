"""Rulings C0.3 (two stock ages, realistic transfers) and C0.4 (target coverage from the horizon).

U5 is received by D1 on 2022-01-28 and transferred to D2 on 2022-02-15. On 2022-02-20 its total
inventory age is 23 days, of which D2 has held it for 5.
"""
from datetime import date
from decimal import Decimal

import pandas as pd
import pytest

from validation.checks import failed, run_all

d = date.fromisoformat


def results(t, **kw):
    return {r.check: r for r in run_all(t, **({"age_basis": "original"} | kw))}


def fail_set(t, **kw):
    return {r.check for r in failed(run_all(t, **({"age_basis": "original"} | kw)))}


def add_row(t, table, **values):
    t[table] = pd.concat([t[table], pd.DataFrame([values])], ignore_index=True)


@pytest.fixture
def two_ages(tables):
    s = tables["inventory_snapshot"]
    u5 = s.unit_id == "U5"
    s.loc[u5, "days_in_stock"] = [(x - d("2022-01-28")).days for x in s.snapshot_date[u5]]
    return tables


def at(t, unit, day):
    s = t["inventory_snapshot"]
    return (s.unit_id == unit) & (s.snapshot_date == d(day))


def test_total_age_and_time_at_current_dealer_are_both_exact(two_ages):
    row = two_ages["inventory_snapshot"][at(two_ages, "U5", "2022-02-20")].iloc[0]
    assert (row.days_in_stock, row.days_at_dealer) == (23, 5)
    assert fail_set(two_ages) == set()


def test_time_at_dealer_must_restart_on_transfer(two_ages):
    two_ages["inventory_snapshot"].loc[at(two_ages, "U5", "2022-02-20"), "days_at_dealer"] = 23
    assert fail_set(two_ages) == {"inventory.days_at_dealer"}


def test_total_age_must_not_restart_on_transfer(two_ages):
    two_ages["inventory_snapshot"].loc[at(two_ages, "U5", "2022-02-20"), "days_in_stock"] = 5
    assert fail_set(two_ages) == {"inventory.days_in_stock"}


def test_missing_time_at_dealer_fails_without_hiding_other_checks(two_ages):
    two_ages["inventory_snapshot"] = two_ages["inventory_snapshot"].drop(columns="days_at_dealer")
    assert fail_set(two_ages) == {"inventory.days_at_dealer"}
    assert "lifecycle.engine_hours_monotonic" in results(two_ages)


def sell_after_transfer(t, unit, transferred, sold, n):
    """Add one transferred unit: received by D1 on 2022-02-28, moved to D2, retailed to C2."""
    add_row(t, "equipment_unit", unit_id=unit, product_id="P1", manufactured_on=d("2022-02-01"), origin="new")
    add_row(t, "wholesale_shipment", shipment_id=f"S{unit}", unit_id=unit, dealer_id="D1",
            shipped_on=d("2022-02-25"), received_on=d("2022-02-28"), invoice_usd=Decimal("1.00"),
            floorplan_expiry_on=None)
    for kind, day, frm, to, src in (("receipt", "2022-02-28", None, "D1", f"S{unit}"),
                                    ("transfer", transferred, "D1", "D2", f"T{unit}"),
                                    ("retail", sold, "D2", None, f"R{unit}")):
        add_row(t, "inventory_movement", movement_id=f"{kind}{n}", unit_id=unit, event_date=d(day),
                event_type=kind, from_dealer_id=frm, to_dealer_id=to, source_event_id=src)


def holding(t):
    return results(t)["inventory.transfer_holding_period"].status


def test_transfers_that_are_always_sold_the_same_day_fail(two_ages):
    for n in range(4):
        sell_after_transfer(two_ages, f"X{n}", "2022-03-02", "2022-03-02", n)
    assert holding(two_ages) == "fail"


def test_an_occasional_same_day_sale_is_allowed(two_ages):
    for n, sold in enumerate(["2022-03-02", "2022-03-20", "2022-04-11", "2022-05-30"]):
        sell_after_transfer(two_ages, f"X{n}", "2022-03-02", sold, n)
    assert holding(two_ages) == "pass"


def add_targets(t, *months):
    for m in months:
        add_row(t, "sales_target", dealer_id="D1", product_family="tractor_high_hp", month=d(m),
                target_retail_usd=Decimal("1.00"), target_retail_units=1, planned_on=d("2021-10-15"))


def test_targets_must_cover_the_horizon_after_the_last_observed_month(two_ages):
    kw = {"history_end": "2026-10-31"}
    add_targets(two_ages, "2026-10-01", "2026-11-01", "2026-12-01")
    assert fail_set(two_ages, **kw) == {"targets.horizon_coverage"}
    add_targets(two_ages, "2027-01-01")
    assert fail_set(two_ages, **kw) == set()


def test_target_limit_follows_the_declared_horizon_not_a_fixed_date(two_ages):
    add_targets(two_ages, "2026-10-01", "2026-11-01", "2026-12-01", "2027-01-01", "2027-02-01")
    assert fail_set(two_ages) == {"dates.range.sales_target.month"}
    assert fail_set(two_ages, horizon_months=4) == set()


def test_coverage_is_skipped_not_passed_when_no_target_reaches_the_last_month(two_ages):
    assert results(two_ages)["targets.horizon_coverage"].status == "skip"


@pytest.mark.parametrize("declared", [0, 1, 2])
def test_a_producer_cannot_shrink_the_horizon_below_the_contract(two_ages, declared):
    assert "targets.horizon_declared" in fail_set(two_ages, horizon_months=declared)


def test_same_day_limit_is_set_by_the_validator_operator(two_ages):
    for n, sold in enumerate(["2022-03-02", "2022-03-02", "2022-04-11", "2022-05-30"]):
        sell_after_transfer(two_ages, f"X{n}", "2022-03-02", sold, n)  # 2 of 4 same day
    assert holding(two_ages) == "fail"
    assert results(two_ages, max_same_day_transfer_share=0.5)["inventory.transfer_holding_period"].status == "pass"


def test_manifest_cannot_change_the_same_day_limit(two_ages, tmp_path):
    import json
    from test_runner import write
    from validation.run import main
    for n, sold in enumerate(["2022-03-02", "2022-03-02", "2022-04-11", "2022-05-30"]):
        sell_after_transfer(two_ages, f"X{n}", "2022-03-02", sold, n)  # 2 of 4 same day
    write(tmp_path, two_ages, {"build_id": "f", "inventory_age_basis": "original",
                               "max_same_day_transfer_share": 1.0})
    # Only the holding status matters here: the helper adds movements without sale or snapshot rows.
    def holding_status(*args):
        report = tmp_path / "r.json"
        main(["--data-dir", str(tmp_path), "--report", str(report), *args])
        return next(r["status"] for r in json.loads(report.read_text())["results"]
                    if r["check"] == "inventory.transfer_holding_period")

    assert holding_status() == "fail"
    assert holding_status("--max-same-day-transfer-share", "0.5") == "pass"


@pytest.mark.parametrize("seed", [0, 1, 2, 3, 4])
def test_holding_check_matches_a_direct_count_for_random_transfer_patterns(two_ages, seed):
    rng = __import__("numpy").random.default_rng(seed)
    delays = rng.choice([0, 0, 3, 10, 40], size=int(rng.integers(3, 9)))
    for n, lag in enumerate(delays):
        sell_after_transfer(two_ages, f"X{n}", "2022-03-02", str(d("2022-03-02") + pd.Timedelta(days=int(lag)))[:10], n)
    expected = "fail" if (delays == 0).sum() > 0.25 * len(delays) else "pass"
    assert holding(two_ages) == expected
