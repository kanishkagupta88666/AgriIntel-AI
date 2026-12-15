"""Hand-built INVENTED snapshot for metric tests. Not real, not generated, never loaded by application code.

Story (as_of 2026-10-31; every expected number in test_metrics.py is calculated from these rows by hand):
  D0000 T01: sells 100k+50k row_crop (Aug) and 200k combine (Sep); targets Aug 120k, Sep 100k+150k, Oct 100k,
             Nov 90k (planned 2026-10-15) and Dec 80k (planned 2026-11-20, after as_of, must be ignored).
  D0001 T01: sells 80k (Aug) and 90k (Oct) row_crop; targets Aug 60k, Sep 0 (zero), Oct 60k.
  D0002 T02: sells 300k combine (Aug); target Aug 250k only.
  D0003 T02: sells 10k (Aug); no target rows at all.   D0004 T02: sells 20k (Aug); targets all 0.
  Wholesale: 70k (Aug), 30k (Sep), 40k (Oct) in period, plus a 999,999 historical receipt that must never count.
  Stock snapshots on Sundays 2026-10-18 and 2026-10-25.
"""
import json
from pathlib import Path

import duckdb

BUILD = "fixture-build-001"
D = lambda s: f"DATE '{s}'"  # noqa: E731


def make(root: Path, as_of="2026-10-31") -> Path:
    gold = root / "gold" / BUILD
    gold.mkdir(parents=True)
    con = duckdb.connect(str(gold / "warehouse.duckdb"))
    con.execute("CREATE TABLE build_info AS SELECT ? AS data_build_id, DATE '2026-10-31' AS as_of_date, "
                "'synthetic' AS source_kind, DATE '2022-01-01' AS history_start", [BUILD])
    con.execute("CREATE TABLE territory(territory_id VARCHAR, name VARCHAR)")
    con.execute("INSERT INTO territory VALUES ('T01','Fixture North'),('T02','Fixture South')")
    con.execute("CREATE TABLE dealer(dealer_id VARCHAR, territory_id VARCHAR, size_band VARCHAR)")
    con.execute("INSERT INTO dealer VALUES ('D0000','T01','large'),('D0001','T01','small'),"
                "('D0002','T02','medium'),('D0003','T02','small'),('D0004','T02','small')")
    con.execute("CREATE TABLE product(product_id VARCHAR, product_family VARCHAR, hp_band VARCHAR)")
    con.execute("INSERT INTO product VALUES ('P0000','row_crop_tractor','140-299'),('P0001','combine','300+')")
    prod = {0: "P0000", 1: "P0000", 2: "P0001", 3: "P0000", 4: "P0000", 5: "P0001", 6: "P0000", 7: "P0001",
            8: "P0000", 9: "P0000", 10: "P0000", 11: "P0001", 12: "P0000", 13: "P0000"}
    con.execute("CREATE TABLE equipment_unit(unit_id VARCHAR, product_id VARCHAR)")
    con.executemany("INSERT INTO equipment_unit VALUES (?, ?)", [(f"EU{u:07d}", p) for u, p in prod.items()])
    con.execute("CREATE TABLE retail_sale(sale_id VARCHAR, unit_id VARCHAR, dealer_id VARCHAR, sale_date DATE, "
                "retail_usd DECIMAL(18,2), discount_usd DECIMAL(18,2))")
    sales = [(0, "D0000", "2026-08-05", 100_000), (1, "D0000", "2026-08-20", 50_000), (2, "D0000", "2026-09-10", 200_000),
             (3, "D0001", "2026-08-12", 80_000), (4, "D0001", "2026-10-03", 90_000), (5, "D0002", "2026-08-30", 300_000),
             (12, "D0003", "2026-08-08", 10_000), (13, "D0004", "2026-08-09", 20_000)]
    con.executemany("INSERT INTO retail_sale VALUES (?, ?, ?, ?, ?, 1000)",
                    [(f"RS{i:07d}", f"EU{u:07d}", d, dt, v) for i, (u, d, dt, v) in enumerate(sales)])
    con.execute("CREATE TABLE wholesale_shipment(shipment_id VARCHAR, unit_id VARCHAR, dealer_id VARCHAR, "
                "received_on DATE, invoice_usd DECIMAL(18,2), is_historical_receipt BOOLEAN)")
    ws = [(6, "D0000", "2026-08-10", 70_000, False), (7, "D0000", "2026-09-05", 30_000, False),
          (8, "D0000", "2021-12-01", 999_999, True), (9, "D0001", "2026-10-20", 40_000, False)]
    con.executemany("INSERT INTO wholesale_shipment VALUES (?, ?, ?, ?, ?, ?)",
                    [(f"WS{i:07d}", f"EU{u:07d}", d, dt, v, h) for i, (u, d, dt, v, h) in enumerate(ws)])
    con.execute("CREATE TABLE sales_target(dealer_id VARCHAR, product_family VARCHAR, month DATE, "
                "target_retail_usd DECIMAL(18,2), planned_on DATE)")
    tg = [("D0000", "row_crop_tractor", "2026-08-01", 120_000, "2025-10-15"), ("D0000", "row_crop_tractor", "2026-09-01", 100_000, "2025-10-15"),
          ("D0000", "combine", "2026-09-01", 150_000, "2025-10-15"), ("D0000", "row_crop_tractor", "2026-10-01", 100_000, "2025-10-15"),
          ("D0000", "row_crop_tractor", "2026-11-01", 90_000, "2026-10-15"), ("D0000", "row_crop_tractor", "2026-12-01", 80_000, "2026-11-20"),
          ("D0001", "row_crop_tractor", "2026-08-01", 60_000, "2025-10-15"), ("D0001", "row_crop_tractor", "2026-09-01", 0, "2025-10-15"),
          ("D0001", "row_crop_tractor", "2026-10-01", 60_000, "2025-10-15"), ("D0002", "combine", "2026-08-01", 250_000, "2025-10-15"),
          ("D0004", "row_crop_tractor", "2026-08-01", 0, "2025-10-15"), ("D0004", "row_crop_tractor", "2026-09-01", 0, "2025-10-15"),
          ("D0004", "row_crop_tractor", "2026-10-01", 0, "2025-10-15")]
    con.executemany("INSERT INTO sales_target VALUES (?, ?, ?, ?, ?)", tg)
    con.execute("CREATE TABLE inventory_snapshot(snapshot_date DATE, unit_id VARCHAR, dealer_id VARCHAR, product_id VARCHAR, "
                "days_in_stock INTEGER, days_at_dealer INTEGER, floorplan_expiry_on DATE)")
    snap = [("2026-10-25", 6, "D0000", 76, 76, "2026-11-10"), ("2026-10-25", 7, "D0000", 50, 50, "2027-03-01"),
            ("2026-10-25", 8, "D0000", 329, 100, None), ("2026-10-25", 9, "D0001", 5, 5, "2026-12-01"),
            ("2026-10-25", 10, "D0003", 30, 30, None), ("2026-10-25", 11, "D0004", 60, 60, None),
            ("2026-10-18", 6, "D0000", 69, 69, "2026-11-10"), ("2026-10-18", 7, "D0000", 43, 43, "2027-03-01"),
            ("2026-10-18", 8, "D0000", 322, 93, None)]
    con.executemany("INSERT INTO inventory_snapshot VALUES (?, ?, ?, ?, ?, ?, ?)",
                    [(d, f"EU{u:07d}", dl, prod[u], a, b, e) for d, u, dl, a, b, e in snap])
    con.execute("CHECKPOINT")
    con.close()
    (root / "gold" / "active.json").write_text(json.dumps({
        "data_build_id": BUILD, "as_of_date": as_of, "risk_model_id": None, "forecast_model_id": None,
        "index_id": None, "published_at": "2026-12-15T00:00:00+00:00"}))
    return root
