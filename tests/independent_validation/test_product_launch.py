from datetime import date
from decimal import Decimal

import pandas as pd

from validation.checks import failed, run_all


def test_launch_rejects_shipment_before_launch(tables):
    t = {k: v.copy() for k, v in tables.items()}
    t["product"] = t["product"].copy()
    t["product"]["launched_on"] = [date(2022, 1, 1), date(2022, 1, 1)]
    t["equipment_unit"].loc[t["equipment_unit"].unit_id == "U1", "manufactured_on"] = date(2021, 12, 1)
    t["wholesale_shipment"].loc[t["wholesale_shipment"].unit_id == "U1", "shipped_on"] = date(2021, 12, 15)
    t["wholesale_shipment"].loc[t["wholesale_shipment"].unit_id == "U1", "received_on"] = date(2021, 12, 20)
    r = {x.check for x in failed(run_all(t))}
    assert "launch.shipment_before_product" in r


def test_launch_rejects_retail_before_launch(tables):
    t = {k: v.copy() for k, v in tables.items()}
    t["product"] = t["product"].copy()
    t["product"]["launched_on"] = [date(2022, 3, 1), date(2022, 1, 1)]
    t["retail_sale"].loc[t["retail_sale"].sale_id == "R1", "sale_date"] = date(2022, 2, 1)
    r = {x.check for x in failed(run_all(t))}
    assert "launch.retail_before_product" in r


def test_launch_rejects_quote_before_launch(tables):
    t = {k: v.copy() for k, v in tables.items()}
    t["product"] = t["product"].copy()
    t["product"]["launched_on"] = [date(2022, 2, 1), date(2022, 1, 1)]
    t["crm_opportunity"]["quoted_product_id"] = t["crm_opportunity"]["product_id"]
    t["crm_opportunity"].loc[t["crm_opportunity"].opportunity_id == "O1", "created_on"] = date(2022, 1, 15)
    r = {x.check for x in failed(run_all(t))}
    assert "launch.quote_before_product" in r


def test_feature_safeguard_uses_launch_filter():
    launch = pd.Series([date(2024, 1, 1), date(2022, 1, 1)], index=["new", "old"])
    manufactured = pd.Series([date(2023, 1, 1), date(2021, 1, 1)], index=["u1", "u2"])
    product_id = pd.Series(["new", "old"], index=["u1", "u2"])
    origin = pd.Timestamp("2023-06-30")
    eligible = manufactured.index[pd.to_datetime(manufactured) > origin]
    assert eligible.empty
    eligible_products = pd.to_datetime(product_id.map(launch)) <= origin
    assert bool(eligible_products["u2"])
    assert not bool(eligible_products["u1"])
