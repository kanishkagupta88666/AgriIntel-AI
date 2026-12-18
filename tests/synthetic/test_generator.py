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


# --- regression tests for the first independent validation run (P0.1, docs/architecture/INTERFACE_CONTRACTS.md C0)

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


# --- Agent 1 task 1: rulings C0.2 to C0.5 (tests written before the generator change)

def test_generator_version_moved_past_1a1():
    assert generate.GENERATOR_VERSION != "1a.1"


def test_transfers_rebalance_stock_with_a_holding_period(tables):
    mv, rs = tables["inventory_movement"], tables["retail_sale"]
    tr = mv[mv["event_type"] == "transfer"]
    assert len(tr) >= 20, "rebalancing must produce a meaningful number of transfers"
    arrived = tr.groupby("unit_id")["event_date"].max()
    sold = rs[rs["unit_id"].isin(arrived.index)].copy()
    sold["gap"] = sold["sale_date"] - sold["unit_id"].map(arrived)
    assert (sold["gap"] >= 0).all()
    assert (sold["gap"] == 0).mean() <= 0.25      # C0.3 limit (simulation-quality assumption)
    assert (sold["gap"] >= 7).any()                # some units are held for at least a week first


def test_some_transferred_units_appear_in_receiving_dealers_weekly_stock(tables):
    mv, snap = tables["inventory_movement"], tables["inventory_snapshot"]
    tr = mv[mv["event_type"] == "transfer"]
    keys = set(zip(snap["unit_id"], snap["dealer_id"]))
    seen = sum((u, d) in keys for u, d in zip(tr["unit_id"], tr["to_dealer_id"]))
    assert seen >= 10


def test_days_at_dealer_restarts_on_transfer_but_days_in_stock_does_not(tables):
    mv, snap = tables["inventory_movement"], tables["inventory_snapshot"]
    assert "days_at_dealer" in snap
    assert (snap["days_at_dealer"] <= snap["days_in_stock"]).all() and (snap["days_at_dealer"] >= 0).all()
    moved = set(mv.loc[mv["event_type"] == "transfer", "unit_id"])
    after = snap[snap["unit_id"].isin(moved) & (snap["days_at_dealer"] < snap["days_in_stock"])]
    assert len(after) > 0                            # transfer shortened days_at_dealer, never days_in_stock
    never = snap[~snap["unit_id"].isin(moved)]
    assert (never["days_at_dealer"] == never["days_in_stock"]).all()
    # days_in_stock keeps growing by exactly 7 between consecutive snapshots of one unit
    s = snap.sort_values(["unit_id", "snapshot_date"])
    assert (s.groupby("unit_id")["days_in_stock"].diff().dropna() == 7).all()


def test_targets_cover_every_forecast_horizon_month(tables):
    cfg = tiny_cfg()
    assert cfg["forecast_horizon_months"] == 3
    tg = tables["sales_target"]
    months = sorted(set(tg["month"]))
    horizon = [d("2026-11-01"), d("2026-12-01"), d("2027-01-01")]
    last = tg[tg["month"] == d("2026-10-01")][["dealer_id", "product_family"]]
    assert len(last) > 0
    for m in horizon:
        got = tg[tg["month"] == m][["dealer_id", "product_family"]]
        assert len(last.merge(got)) == len(last), m
    assert months[-1] == d("2027-01-01")             # nothing beyond the declared horizon
    jan = tg[tg["month"] == d("2027-01-01")]
    assert (jan["planned_on"] == d("2026-10-15")).all()


def test_manifest_declares_validator_keys(tmp_path):
    m = generate.write(tiny_cfg(), tmp_path)
    assert m["config_hash"] == m["config_sha256"]
    assert m["history_start"] == "2022-01-01" and m["history_end"] == "2026-10-31"
    assert m["snapshot_weekday"] == "sunday"
    assert m["inventory_age_basis"] == "original"
    assert m["forecast_horizon_months"] == 3
    assert m["retail_usd_basis"] == "net_of_discount"
    assert "days_at_dealer" in m["tables"]["inventory_snapshot"]["schema"]


def test_engine_hours_rise_with_age_for_each_unit(tables):
    # C0.2 evidence under a name that is not xfail-marked, so the fix is visible while the lead owns the marker.
    s = tables["service_record"].dropna(subset=["engine_hours"]).sort_values(["unit_id", "service_date"], kind="stable")
    d_ = s["engine_hours"].astype("int64").groupby(s["unit_id"]).diff().dropna()
    assert len(d_) > 100 and (d_ >= 0).all()


@pytest.mark.parametrize("seed", [7, 2026])
def test_other_seeds_build_and_pass_internal_validation(seed):
    # regression: a transfer scheduled in the last week was dated after end_date for some seeds
    cfg = json.loads((ROOT / "config/generation/dev.json").read_text())  # full dev scale: tiny never hit it
    cfg["seed"] = seed
    t = generate.build(cfg)
    assert validation.validate(t, cfg) == []
    assert t["inventory_movement"]["event_date"].max() <= d(cfg["end_date"])


def test_generator_is_v2_and_crm_is_created_before_outcomes(tables):
    from pipelines.synthetic.generate import GENERATOR_VERSION
    assert GENERATOR_VERSION == "2.0"
    ev = tables["crm_stage_event"].sort_values(["opportunity_id", "sequence"])
    last = ev.groupby("opportunity_id").tail(1)
    mix = last.stage.value_counts(normalize=True)
    # won is a minority; lost, stale and still-open opportunities all exist
    assert 0.05 < mix.get("won", 0) < 0.5 and mix.get("lost", 0) > 0.1
    assert mix.get("lead", 0) + mix.get("quote", 0) + mix.get("negotiation", 0) > 0.02   # still open at the end of history (censored)
    paths = ev.groupby("opportunity_id").stage.agg("->".join)
    assert paths[paths.str.endswith("won")].nunique() >= 2            # won paths vary (G-05)
    assert tables["retail_sale"].opportunity_id.isna().mean() < 0.4   # walk-ins and nothing more than that stay unlinked


def test_open_pipeline_does_not_reveal_which_opportunities_will_be_won(tables):
    """At an origin, opportunities that will later be won and ones that will never close are both open and look alike
    in age and stage: the outcome must not be readable from what is known at the origin."""
    ev, opp = tables["crm_stage_event"], tables["crm_opportunity"]
    origin = (opp.created_on.min() + (opp.created_on.max() - opp.created_on.min()) * 0.5)
    known = ev[ev.event_date <= origin]
    top = known.sort_values(["opportunity_id", "sequence"]).groupby("opportunity_id").tail(1)
    still_open = top[~top.stage.isin(["won", "lost"])]
    final = ev.sort_values(["opportunity_id", "sequence"]).groupby("opportunity_id").tail(1).set_index("opportunity_id").stage
    outcome = still_open.opportunity_id.map(final)
    assert outcome.eq("won").mean() < 0.6                              # not all open pipeline converts
    assert outcome.isin(["lost", "lead", "quote", "negotiation"]).mean() > 0.3
