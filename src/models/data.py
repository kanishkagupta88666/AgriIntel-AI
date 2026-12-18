"""Load a Gold snapshot's tables (read-only, one build ID).

Dates become datetime64, money becomes float. All data is SYNTHETIC.
"""
from pathlib import Path

from database import paths
from models.candidates import read_warehouse

def load_tables(root: Path | None = None) -> tuple[dict, dict]:
    """Return (tables, info) for the snapshot `gold/active.json` names under `root`; info has data_build_id and as_of_date."""
    active = paths.read_active(root)
    if not active:
        raise RuntimeError(f"no snapshot published under {paths.gold_dir(root)}")
    return read_warehouse(paths.gold_dir(root) / active["data_build_id"] / "warehouse.duckdb")
