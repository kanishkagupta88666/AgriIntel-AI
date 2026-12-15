"""Hand-constructed valid fixture. Every row, including all 23 inventory snapshot rows, is
written by hand from the event story below (not derived by code), so it independently
tests the validator. Synthetic illustrative identifiers only.

Story (2022):
- U3 (combine P2) is opening stock at D2 on 2022-01-01; sold by D2 to C2 on 2022-02-20.
- U1, U2 (tractor P1) shipped 01-10, received by D1 01-14. U1 sold to C1 on 02-08 (opp O1).
- U5 (P1) received by D1 01-28, transferred D1 -> D2 on 02-15, still in stock.
- U4 (P1) is legacy fleet owned by C3 since 2015; serviced 03-01 and 09-01.
- O2 lost; O3 still open (censored).
Snapshots every Sunday 2022-01-02 .. 2022-02-27; days_in_stock on the 'dealer' basis
(reset on transfer; opening stock counted from the opening event).
"""
from datetime import date
from decimal import Decimal as D

import pandas as pd
import pytest


def d(s):
    return date.fromisoformat(s) if s else None


def df(cols, rows):
    return pd.DataFrame([dict(zip(cols, r)) for r in rows], columns=cols)


FP1, FP5 = "2022-07-14", "2022-07-28"
SNAPSHOT_ROWS = [  # date, unit, dealer, product, days_in_stock, floorplan
    ("2022-01-02", "U3", "D2", "P2", 1, None), ("2022-01-09", "U3", "D2", "P2", 8, None),
    ("2022-01-16", "U3", "D2", "P2", 15, None), ("2022-01-16", "U1", "D1", "P1", 2, FP1),
    ("2022-01-16", "U2", "D1", "P1", 2, FP1),
    ("2022-01-23", "U3", "D2", "P2", 22, None), ("2022-01-23", "U1", "D1", "P1", 9, FP1),
    ("2022-01-23", "U2", "D1", "P1", 9, FP1),
    ("2022-01-30", "U3", "D2", "P2", 29, None), ("2022-01-30", "U1", "D1", "P1", 16, FP1),
    ("2022-01-30", "U2", "D1", "P1", 16, FP1), ("2022-01-30", "U5", "D1", "P1", 2, FP5),
    ("2022-02-06", "U3", "D2", "P2", 36, None), ("2022-02-06", "U1", "D1", "P1", 23, FP1),
    ("2022-02-06", "U2", "D1", "P1", 23, FP1), ("2022-02-06", "U5", "D1", "P1", 9, FP5),
    ("2022-02-13", "U3", "D2", "P2", 43, None), ("2022-02-13", "U2", "D1", "P1", 30, FP1),
    ("2022-02-13", "U5", "D1", "P1", 16, FP5),
    ("2022-02-20", "U2", "D1", "P1", 37, FP1), ("2022-02-20", "U5", "D2", "P1", 5, FP5),
    ("2022-02-27", "U2", "D1", "P1", 44, FP1), ("2022-02-27", "U5", "D2", "P1", 12, FP5),
]


def make_tables() -> dict:
    t = {}
    t["territory"] = df(["territory_id", "name"], [("T1", "Corn Belt"), ("T2", "Great Plains")])
    t["dealer"] = df(["dealer_id", "territory_id", "state", "county_fips", "capacity_units",
                      "size_band", "opened_on"],
                     [("D1", "T1", "IA", "19153", 40, "large", d("2010-01-01")),
                      ("D2", "T2", "NE", "31055", 25, "medium", d("2012-05-01"))])
    t["dealer_brand"] = df(["dealer_id", "brand"], [("D1", "BrandA"), ("D2", "BrandA")])
    t["customer"] = df(["customer_id", "home_dealer_id", "county_fips", "state", "crop_segment",
                        "acres", "registered_on"],
                       [("C1", "D1", "19153", "IA", "corn_soy", 1200.0, d("2018-03-01")),
                        ("C2", "D2", "31055", "NE", "wheat", 2500.0, d("2016-07-01")),
                        ("C3", "D1", "19169", "IA", "corn_soy", 800.0, d("2014-01-15"))])
    t["product"] = df(["product_id", "brand", "product_family", "hp_band", "horsepower",
                       "simulated_list_price_usd"],
                      [("P1", "BrandA", "tractor_high_hp", "300+", 350.0, D("450000.00")),
                       ("P2", "BrandA", "combine", "na", None, D("600000.00"))])
    t["equipment_unit"] = df(["unit_id", "product_id", "manufactured_on", "origin"],
                             [("U1", "P1", d("2022-01-05"), "new"), ("U2", "P1", d("2022-01-05"), "new"),
                              ("U3", "P2", d("2021-06-01"), "opening_stock"),
                              ("U4", "P1", d("2015-03-01"), "legacy_fleet"),
                              ("U5", "P1", d("2022-01-20"), "new")])
    t["fleet_ownership"] = df(["ownership_id", "unit_id", "customer_id", "start_date", "end_date",
                               "acquisition_type"],
                              [("W1", "U4", "C3", d("2015-04-01"), None, "legacy"),
                               ("W2", "U1", "C1", d("2022-02-08"), None, "new_retail"),
                               ("W3", "U3", "C2", d("2022-02-20"), None, "new_retail")])
    t["wholesale_shipment"] = df(["shipment_id", "unit_id", "dealer_id", "shipped_on", "received_on",
                                  "invoice_usd", "floorplan_expiry_on"],
                                 [("S1", "U1", "D1", d("2022-01-10"), d("2022-01-14"), D("400000.00"), d(FP1)),
                                  ("S2", "U2", "D1", d("2022-01-10"), d("2022-01-14"), D("400000.00"), d(FP1)),
                                  ("S5", "U5", "D1", d("2022-01-25"), d("2022-01-28"), D("405000.00"), d(FP5))])
    t["retail_sale"] = df(["sale_id", "unit_id", "dealer_id", "customer_id", "sale_date", "retail_usd",
                           "discount_usd", "finance_flag", "opportunity_id"],
                          [("R1", "U1", "D1", "C1", d("2022-02-08"), D("430000.00"), D("10000.00"), True, "O1"),
                           ("R2", "U3", "D2", "C2", d("2022-02-20"), D("580000.00"), D("0.00"), False, None)])
    t["inventory_movement"] = df(["movement_id", "unit_id", "event_date", "event_type", "from_dealer_id",
                                  "to_dealer_id", "source_event_id"],
                                 [("M0", "U3", d("2022-01-01"), "opening", None, "D2", "OPEN-U3"),
                                  ("M1", "U1", d("2022-01-14"), "receipt", None, "D1", "S1"),
                                  ("M2", "U2", d("2022-01-14"), "receipt", None, "D1", "S2"),
                                  ("M5", "U5", d("2022-01-28"), "receipt", None, "D1", "S5"),
                                  ("M3", "U1", d("2022-02-08"), "retail", "D1", None, "R1"),
                                  ("M6", "U5", d("2022-02-15"), "transfer", "D1", "D2", "TR1"),
                                  ("M4", "U3", d("2022-02-20"), "retail", "D2", None, "R2")])
    t["inventory_snapshot"] = df(["snapshot_date", "unit_id", "dealer_id", "product_id", "days_in_stock",
                                  "floorplan_expiry_on"],
                                 [(d(a), u, dl, p, n, d(f)) for a, u, dl, p, n, f in SNAPSHOT_ROWS])
    # The hand-written ages above count from arrival at the current dealer.
    t["inventory_snapshot"]["days_at_dealer"] = t["inventory_snapshot"]["days_in_stock"]
    t["crm_opportunity"] = df(["opportunity_id", "customer_id", "dealer_id", "product_id", "created_on",
                               "quoted_value_usd"],
                              [("O1", "C1", "D1", "P1", d("2022-01-03"), D("440000.00")),
                               ("O2", "C2", "D2", "P2", d("2022-01-05"), D("610000.00")),
                               ("O3", "C3", "D1", "P1", d("2022-02-10"), D("455000.00"))])
    t["crm_stage_event"] = df(["stage_event_id", "opportunity_id", "event_date", "stage", "sequence"],
                              [("E1", "O1", d("2022-01-03"), "lead", 1), ("E2", "O1", d("2022-01-10"), "quote", 2),
                               ("E3", "O1", d("2022-01-20"), "negotiation", 3),
                               ("E4", "O1", d("2022-02-01"), "won", 4),
                               ("E5", "O2", d("2022-01-05"), "lead", 1), ("E6", "O2", d("2022-01-12"), "quote", 2),
                               ("E7", "O2", d("2022-01-30"), "lost", 3),
                               ("E8", "O3", d("2022-02-10"), "lead", 1)])
    t["service_record"] = df(["service_id", "unit_id", "customer_id", "dealer_id", "service_date",
                              "engine_hours", "service_type", "labor_usd"],
                             [("SV1", "U4", "C3", "D1", d("2022-03-01"), 4200.0, "maintenance", D("850.00")),
                              ("SV2", "U1", "C1", "D1", d("2022-06-01"), 150.0, "warranty", D("0.00")),
                              ("SV3", "U4", "C3", "D1", d("2022-09-01"), 4500.0, "repair", D("1900.00"))])
    t["parts_transaction"] = df(["parts_id", "service_id", "customer_id", "dealer_id", "unit_id",
                                 "transaction_date", "category", "quantity", "net_usd"],
                                [("PT1", "SV1", "C3", "D1", "U4", d("2022-03-01"), "filters", 4, D("220.00")),
                                 ("PT2", None, "C2", "D2", None, d("2022-04-01"), "lubricants", 2, D("75.00"))])
    t["sales_target"] = df(["dealer_id", "product_family", "month", "target_retail_usd",
                            "target_retail_units", "planned_on"],
                           [("D1", "tractor_high_hp", d("2022-01-01"), D("400000.00"), 1, d("2021-10-15")),
                            ("D1", "tractor_high_hp", d("2022-02-01"), D("450000.00"), 1, d("2021-10-15")),
                            ("D1", "tractor_high_hp", d("2022-03-01"), D("900000.00"), 2, d("2021-10-15")),
                            ("D2", "combine", d("2022-02-01"), D("600000.00"), 1, d("2021-10-15"))])
    return t


@pytest.fixture
def tables():
    return make_tables()
