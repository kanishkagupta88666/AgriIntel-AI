"""Smoke and integrity tests for the Phase 1A synthetic generator."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import pytest

from pipelines.synthetic import generate, inventory, validation

ROOT = Path(__file__).resolve().parents[2]


def tiny_cfg():
    cfg = json.loads((ROOT / "config/generation/dev.json").read_text())
    cfg.update(profile="test_tiny", n_dealers=6, n_customers=500, n_products=30, target_retail_units=1200)
    return cfg


@pytest.fixture(scope="module")
def tables():
    return generate.build(tiny_cfg())


def d(s):
    return generate.day(s)


def test_tiny_build_passes_all_validation_gates(tables):
    assert validation.validate(tables, tiny_cfg()) == []
    assert len(tables["retail_sale"]) > 500
    assert len(tables["inventory_snapshot"]) > 0


def test_generation_is_reproducible_for_same_seed():
    a, b = generate.build(tiny_cfg()), generate.build(tiny_cfg())
    for name in a:
        pd.testing.assert_frame_equal(a[name], b[name], check_like=False)


def test_different_seed_changes_output():
    cfg = tiny_cfg()
    cfg["seed"] = 7
    assert not generate.build(cfg)["retail_sale"].equals(generate.build(tiny_cfg())["retail_sale"])


def test_hand_calculated_stock_ledger():
    # D1: two opening units, sells u0 on Tue 4 Jan, receives u2 on Wed 5 Jan, transfers u1 to D2 on Mon 10 Jan.
    mv = pd.DataFrame({
        "unit_id": [0, 1, 0, 2, 1],
        "event_date": [d("2022-01-01"), d("2022-01-01"), d("2022-01-04"), d("2022-01-05"), d("2022-01-10")],
        "event_type": ["opening", "opening", "retail", "receipt", "transfer"],
        "from_dealer_id": pd.array([None, None, 1, None, 1], dtype="Int64"),
        "to_dealer_id": pd.array([1, 1, None, 1, 2], dtype="Int64"),
    })
    weeks = inventory.week_end_dates(d("2022-01-01"), d("2022-01-16"))
    assert list(weeks) == [d("2022-01-02"), d("2022-01-09"), d("2022-01-16")]
    snap = inventory.expand_snapshots(inventory.stock_intervals(mv, d("2022-01-17")), weeks)
    got = snap.groupby(["snapshot_date", "dealer_id"]).size().to_dict()
    assert got == {(weeks[0], 1): 2, (weeks[1], 1): 2, (weeks[2], 1): 1, (weeks[2], 2): 1}
    led = inventory.ledger_counts(mv, pd.Series({0: 9, 1: 9, 2: 9}), weeks)
    assert led.set_index(["snapshot_date", "dealer_id"])["units"].to_dict() == got


@pytest.mark.parametrize("corrupt, expected", [
    (lambda t: t["retail_sale"].loc.__setitem__((0, "sale_date"), d("2021-06-01")), "date out of window retail_sale.sale_date"),
    (lambda t: t.__setitem__("inventory_snapshot", pd.concat([t["inventory_snapshot"], t["inventory_snapshot"].head(1)])),
     "PK duplicate in inventory_snapshot"),
    (lambda t: t["retail_sale"].loc.__setitem__((0, "customer_id"), 10**7), "FK retail_sale.customer_id -> customer"),
    (lambda t: t["sales_target"].loc.__setitem__((0, "planned_on"), t["sales_target"].loc[0, "month"]),
     "target planned on/after period start"),
    (lambda t: t.__setitem__("inventory_snapshot", t["inventory_snapshot"].drop(index=t["inventory_snapshot"].index[5])),
     "snapshot stock does not reconcile with movement ledger"),
])
def test_deliberately_invalid_records_fail_closed(corrupt, expected):
    t = {k: v.copy() for k, v in generate.build(tiny_cfg()).items()}
    corrupt(t)
    assert expected in validation.validate(t, tiny_cfg())


def test_written_output_and_manifest(tmp_path):
    m = generate.write(tiny_cfg(), tmp_path)
    out = tmp_path / "test_tiny"
    assert (out / "manifest.json").exists() and not (tmp_path / ".test_tiny.tmp").exists()
    for name, e in m["tables"].items():
        tbl = pq.read_table(out / f"{name}.parquet")
        assert tbl.num_rows == e["rows"]
    rs = pq.read_table(out / "retail_sale.parquet")
    assert str(rs.schema.field("retail_usd").type) == "decimal128(18, 2)"
    assert str(rs.schema.field("sale_date").type) == "date32[day]"
    assert rs["sale_id"][0].as_py().startswith("RS")
    assert all(len(x) == 5 for x in pq.read_table(out / "dealer.parquet")["county_fips"].to_pylist())
    assert m["validation"]["status"] == "passed" and m["seed"] == 42
    assert m["total_rows"] == sum(e["rows"] for e in m["tables"].values())


def test_seasonality_and_supply_constraint_present(tables):
    rs = tables["retail_sale"]
    month = generate.months_of(rs["sale_date"].to_numpy())[1]
    spring, late_summer = np.isin(month, [2, 3, 4]).sum(), np.isin(month, [7, 8, 9]).sum()
    assert spring > late_summer  # spring planting-season demand peak
    ws = tables["wholesale_shipment"]
    assert (ws["received_on"] < d("2022-01-01")).sum() > 0  # opening stock exists


# --- regression tests for the first independent validation run (P0.1, docs/INTERFACE_CONTRACTS.md C0)

@pytest.mark.xfail(strict=True, reason="known defect C0.2: hours are drawn independently per visit. "
                   "strict: once the generator is fixed this must be un-marked")
def test_engine_hours_never_decrease_for_a_unit(tables):
    s = tables["service_record"].dropna(subset=["engine_hours"])
    s = s.sort_values(["unit_id", "service_date"], kind="stable")
    drop = s["engine_hours"].astype("int64").groupby(s["unit_id"]).diff() < 0
    assert s["unit_id"].duplicated().any()  # the check needs units with repeat visits
    assert int(drop.sum()) == 0


def test_opening_stock_receipts_are_historical_and_counted_once(tables):
    # C0.1: the pre-history shipment supplies the acquisition date; stock is counted by the opening event only.
    ws, mv = tables["wholesale_shipment"], tables["inventory_movement"]
    origin = tables["equipment_unit"]["origin"]  # unit_id is the row position until IDs are written
    opening_units = set(origin.index[origin == "opening_stock"])
    historical = ws[ws["received_on"] < d("2022-01-01")]
    assert opening_units and set(historical["unit_id"]) == opening_units
    assert historical["unit_id"].is_unique
    by_type = mv[mv["unit_id"].isin(opening_units)].groupby("event_type")["unit_id"].agg(list)
    assert sorted(by_type["opening"]) == sorted(opening_units)
    assert "receipt" not in by_type
