"""Integrity gates for the synthetic dataset (fail closed).

Operates on the in-memory frames from generate.build: integer surrogate keys
(row position for single-column PKs), dates as int days, money as int cents.
validate() returns a list of failure messages; empty means every check passed.
"""
import numpy as np
import pandas as pd

from pipelines.synthetic import inventory

CHECKS = [
    "composite primary keys unique", "foreign keys resolve", "enums valid", "amounts and quantities nonnegative",
    "event dates within history window (opening state exempt)", "shipped <= received <= retail per unit",
    "each new unit retailed at most once", "unit movement sequences valid and match sales",
    "ownership intervals valid and non-overlapping", "service/parts/upgrades within ownership",
    "CRM stages monotonic with at most one terminal, won opps match sales", "targets planned before period",
    "weekly snapshots equal ledger-derived stock (all dealer x product x week)",
]

ENUMS = {
    ("equipment_unit", "origin"): {"opening_stock", "new", "legacy_fleet"},
    ("fleet_ownership", "acquisition_type"): {"legacy_opening", "new_retail"},
    ("inventory_movement", "event_type"): {"opening", "receipt", "retail", "transfer", "adjustment"},
    ("crm_stage_event", "stage"): {"lead", "quote", "negotiation", "won", "lost"},
    ("dealer", "size_band"): {"small", "medium", "large"},
    ("product_compatibility", "status"): {"compatible", "incompatible", "unknown"},
}
TERMINAL = {"won", "lost"}


def validate(t: dict, cfg: dict) -> list:
    start = int(np.datetime64(cfg["start_date"], "D").astype(np.int64))
    end = int(np.datetime64(cfg["end_date"], "D").astype(np.int64))
    fail = []

    def check(ok, msg):
        if not ok:
            fail.append(msg)

    # composite PKs (single-column PKs are generated row positions)
    for name, cols in {"dealer_brand": ["dealer_id", "brand"], "sales_target": ["dealer_id", "product_family", "month"],
                       "inventory_snapshot": ["snapshot_date", "unit_id"],
                       "product_compatibility": ["base_product_id", "upgrade_product_id"]}.items():
        check(not t[name].duplicated(cols).any(), f"PK duplicate in {name}")

    # FKs
    n = {k: len(v) for k, v in t.items()}
    fks = [("dealer", "territory_id", None), ("dealer_brand", "dealer_id", "dealer"), ("customer", "home_dealer_id", "dealer"),
           ("equipment_unit", "product_id", "product"), ("fleet_ownership", "unit_id", "equipment_unit"),
           ("fleet_ownership", "customer_id", "customer"), ("wholesale_shipment", "unit_id", "equipment_unit"),
           ("wholesale_shipment", "dealer_id", "dealer"), ("retail_sale", "unit_id", "equipment_unit"),
           ("retail_sale", "dealer_id", "dealer"), ("retail_sale", "customer_id", "customer"),
           ("retail_sale", "opportunity_id", "crm_opportunity"), ("inventory_movement", "unit_id", "equipment_unit"),
           ("inventory_movement", "from_dealer_id", "dealer"), ("inventory_movement", "to_dealer_id", "dealer"),
           ("inventory_snapshot", "unit_id", "equipment_unit"), ("inventory_snapshot", "dealer_id", "dealer"),
           ("inventory_snapshot", "product_id", "product"), ("crm_opportunity", "customer_id", "customer"),
           ("crm_opportunity", "dealer_id", "dealer"), ("crm_opportunity", "product_id", "product"),
           ("crm_stage_event", "opportunity_id", "crm_opportunity"), ("service_record", "unit_id", "equipment_unit"),
           ("service_record", "customer_id", "customer"), ("service_record", "dealer_id", "dealer"),
           ("parts_transaction", "service_id", "service_record"), ("parts_transaction", "customer_id", "customer"),
           ("parts_transaction", "dealer_id", "dealer"), ("parts_transaction", "unit_id", "equipment_unit"),
           ("upgrade_purchase", "unit_id", "equipment_unit"), ("upgrade_purchase", "upgrade_product_id", "product"),
           ("sales_target", "dealer_id", "dealer"), ("product_compatibility", "base_product_id", "product"),
           ("product_compatibility", "upgrade_product_id", "product")]
    for tbl, col, ref in fks:
        v = t[tbl][col].dropna()
        if ref is None:
            check(v.isin(t["territory"]["territory_id"]).all(), f"FK {tbl}.{col}")
        else:
            check(((v >= 0) & (v < n[ref])).all(), f"FK {tbl}.{col} -> {ref}")

    if fail:  # later checks index by key; stop at broken keys rather than crash
        return fail

    for (tbl, col), allowed in ENUMS.items():
        check(t[tbl][col].isin(allowed).all(), f"enum {tbl}.{col}")

    money = [("wholesale_shipment", "invoice_usd"), ("retail_sale", "retail_usd"), ("retail_sale", "discount_usd"),
             ("crm_opportunity", "quoted_value_usd"), ("service_record", "labor_usd"), ("parts_transaction", "net_usd"),
             ("parts_transaction", "quantity"), ("sales_target", "target_retail_usd"), ("sales_target", "target_retail_units"),
             ("upgrade_purchase", "net_usd"), ("product", "simulated_list_price_usd"), ("dealer", "capacity_units")]
    for tbl, col in money:
        check((t[tbl][col] >= 0).all(), f"negative {tbl}.{col}")

    in_window = [("retail_sale", "sale_date"), ("inventory_movement", "event_date"), ("crm_opportunity", "created_on"),
                 ("crm_stage_event", "event_date"), ("service_record", "service_date"),
                 ("parts_transaction", "transaction_date"), ("upgrade_purchase", "purchase_date"),
                 ("inventory_snapshot", "snapshot_date")]
    for tbl, col in in_window:
        check(t[tbl][col].between(start, end).all(), f"date out of window {tbl}.{col}")
    eu, ws, rs = t["equipment_unit"], t["wholesale_shipment"], t["retail_sale"]
    new_ship = ws[eu["origin"].to_numpy()[ws["unit_id"]] == "new"]
    check(new_ship["shipped_on"].between(start, end).all() and new_ship["received_on"].between(start, end).all(),
          "new shipment dates out of window")
    check((ws["received_on"] < start).sum() == (eu["origin"] == "opening_stock").sum(), "opening-stock exemption mismatch")

    # serial lifecycle
    check(not ws["unit_id"].duplicated().any(), "unit shipped twice")
    check(not rs["unit_id"].duplicated().any(), "new unit retailed twice")
    check((eu["origin"].to_numpy()[rs["unit_id"]] != "legacy_fleet").all(), "legacy unit retailed as new")
    j = rs.merge(ws, on="unit_id", suffixes=("", "_ws"))
    check(len(j) == len(rs), "retailed unit without shipment")
    check((ws["shipped_on"] <= ws["received_on"]).all() and (j["received_on"] <= j["sale_date"]).all(),
          "shipped <= received <= retail violated")
    check((eu["manufactured_on"].to_numpy()[ws["unit_id"]] <= ws["shipped_on"]).all(), "shipped before manufactured")

    mv = t["inventory_movement"].assign(_r=t["inventory_movement"]["event_type"].map(inventory.EVENT_RANK))
    mv = mv.sort_values(["unit_id", "event_date", "_r"], kind="stable")
    first = mv.groupby("unit_id").head(1)
    check(first["event_type"].isin(["opening", "receipt"]).all(), "unit movement does not start with arrival")
    prev_to = mv.groupby("unit_id")["to_dealer_id"].shift(1)
    has_prev = mv["unit_id"].duplicated()
    check(mv.loc[has_prev, "from_dealer_id"].astype("Int64").eq(prev_to[has_prev].astype("Int64")).fillna(False).all(),
          "movement from_dealer does not match current location (event after exit or wrong dealer)")
    check(not mv["event_type"].isin(["opening", "receipt"]).loc[has_prev].any(), "unit arrived twice")
    mret = mv[mv["event_type"] == "retail"].set_index("unit_id")
    rsi = rs.set_index("unit_id")
    check(len(mret) == len(rs) and (mret.loc[rsi.index, "event_date"] == rsi["sale_date"]).all()
          and (mret.loc[rsi.index, "from_dealer_id"] == rsi["dealer_id"]).all(), "retail movements do not match sales")
    arr = mv[mv["event_type"].isin(["opening", "receipt"])].set_index("unit_id")
    wsi = ws.set_index("unit_id")
    check((arr["to_dealer_id"] == wsi.loc[arr.index, "dealer_id"]).all(), "arrival dealer differs from shipment dealer")

    # ownership
    fo = t["fleet_ownership"]
    check((fo["end_date"].isna() | (fo["end_date"] >= fo["start_date"])).all(), "ownership end before start")
    check(not fo["unit_id"].duplicated().any(), "unit has multiple ownership intervals (resale not modelled)")
    nr = fo[fo["acquisition_type"] == "new_retail"].set_index("unit_id")
    check(len(nr) == len(rs) and (nr.loc[rsi.index, "start_date"] == rsi["sale_date"]).all()
          and (nr.loc[rsi.index, "customer_id"] == rsi["customer_id"]).all(), "new ownership does not match retail sale")
    cust_reg = t["customer"]["registered_on"].to_numpy()
    check((fo["start_date"].to_numpy() >= cust_reg[fo["customer_id"]]).all(), "ownership before customer registration")
    check((rs["sale_date"].to_numpy() >= cust_reg[rs["customer_id"]]).all(), "sale before customer registration")

    fo_i = fo.set_index("unit_id")
    for tbl, col in [("service_record", "service_date"), ("parts_transaction", "transaction_date"), ("upgrade_purchase", "purchase_date")]:
        x = t[tbl].dropna(subset=["unit_id"])
        o = fo_i.loc[x["unit_id"].astype(int)]
        ok = (x[col].to_numpy() >= o["start_date"].to_numpy()) & (o["end_date"].isna().to_numpy() | (x[col].to_numpy() < o["end_date"].fillna(0).to_numpy()))
        if "customer_id" in x:
            ok &= x["customer_id"].to_numpy() == o["customer_id"].to_numpy()
        check(ok.all(), f"{tbl} outside unit ownership")
    pt = t["parts_transaction"].dropna(subset=["service_id"])
    sr = t["service_record"]
    check((pt["transaction_date"].to_numpy() >= sr["service_date"].to_numpy()[pt["service_id"].astype(int)]).all(), "parts before linked service")

    # CRM
    se = t["crm_stage_event"].sort_values(["opportunity_id", "sequence"], kind="stable")
    g = se.groupby("opportunity_id")
    check((g["event_date"].diff().fillna(0) >= 0).all() and (g["sequence"].diff().fillna(1) == 1).all(), "CRM stages not monotonic")
    term = se[se["stage"].isin(TERMINAL)]
    check(not term["opportunity_id"].duplicated().any(), "multiple terminal stages")
    last = g.tail(1)
    check(term.index.isin(last.index).all(), "terminal stage not last")
    check((g.head(1)["stage"] == "lead").all(), "opportunity does not start with lead")
    won = term[term["stage"] == "won"].set_index("opportunity_id")
    linked = rs.dropna(subset=["opportunity_id"]).set_index("opportunity_id")
    check(won.index.sort_values().equals(linked.index.astype(int).sort_values())
          and (won.loc[linked.index.astype(int), "event_date"].to_numpy() == linked["sale_date"].to_numpy()).all(),
          "won opportunities do not match retail sales")
    opp = t["crm_opportunity"]
    check((se["event_date"].to_numpy() >= opp["created_on"].to_numpy()[se["opportunity_id"]]).all(), "stage before opportunity creation")

    st = t["sales_target"]
    check((st["planned_on"] < st["month"]).all(), "target planned on/after period start")

    # inventory snapshot == independent ledger count
    weeks = inventory.week_end_dates(start, end)
    led = inventory.ledger_counts(t["inventory_movement"], eu["product_id"], weeks)
    check((led["units"] >= 0).all(), "negative ledger stock")
    sn = t["inventory_snapshot"].groupby(["dealer_id", "product_id", "snapshot_date"]).size().rename("units").reset_index()
    cmp = led.merge(sn, on=["dealer_id", "product_id", "snapshot_date"], how="outer", suffixes=("_ledger", "_snap")).fillna(0)
    check(len(cmp) > 0 and (cmp["units_ledger"] == cmp["units_snap"]).all(), "snapshot stock does not reconcile with movement ledger")
    check((t["inventory_snapshot"]["days_in_stock"] >= 0).all(), "negative days_in_stock")
    return fail
