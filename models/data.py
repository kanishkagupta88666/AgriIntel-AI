"""Load the tables the models need from the published Gold snapshot (read-only, one build ID).

Dates become datetime64, money becomes float. All data is SYNTHETIC.
"""
from pathlib import Path

import duckdb
import pandas as pd

from database import paths

NEEDED = {
    "dealer": "dealer_id, territory_id, size_band, capacity_units, opened_on",
    "dealer_brand": "dealer_id, brand",
    "retail_sale": "dealer_id, sale_date, CAST(retail_usd AS DOUBLE) AS retail_usd",
    "sales_target": "dealer_id, product_family, month, CAST(target_retail_usd AS DOUBLE) AS target_retail_usd, planned_on",
    "crm_opportunity": "opportunity_id, dealer_id, created_on, CAST(quoted_value_usd AS DOUBLE) AS quoted_value_usd",
    "crm_stage_event": "opportunity_id, event_date, stage, sequence",
    "inventory_snapshot": "snapshot_date, dealer_id, days_in_stock, floorplan_expiry_on",
    "service_record": "dealer_id, service_date, CAST(labor_usd AS DOUBLE) AS labor_usd",
    "parts_transaction": "dealer_id, transaction_date, CAST(net_usd AS DOUBLE) AS net_usd",
}


def load_tables(root: Path | None = None) -> tuple[dict, dict]:
    """Return (tables, info) for the active snapshot; info has data_build_id and as_of_date."""
    active = paths.read_active(root)
    if not active:
        raise RuntimeError(f"no snapshot published under {paths.gold_dir(root)}")
    db = paths.gold_dir(root) / active["data_build_id"] / "warehouse.duckdb"
    con = duckdb.connect(str(db), read_only=True)
    try:
        tables = {n: con.execute(f"SELECT {cols} FROM {n}").df() for n, cols in NEEDED.items()}
        build_id, as_of = con.execute("SELECT data_build_id, as_of_date FROM build_info").fetchone()
    finally:
        con.close()
    for df in tables.values():
        for c in df.columns:
            if c.endswith(("_on", "_date")) or c == "month":
                df[c] = pd.to_datetime(df[c]).astype("datetime64[ns]")
    return tables, {"data_build_id": build_id, "as_of_date": pd.Timestamp(as_of)}
