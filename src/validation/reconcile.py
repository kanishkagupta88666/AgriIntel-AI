"""Independent financial, ownership and stock-ledger reconciliation of a synthetic build.

Each identity is computed from Bronze tables two ways and must agree exactly. It complements
`validation.run`: the checks there test rows; these test totals. Exit code 1 if any identity fails.

Usage: python -m validation.reconcile --data-dir DIR [--report PATH]
"""
import argparse
import json
import sys
from pathlib import Path

import pandas as pd

from .checks import historical_receipts, in_period_wholesale_usd, normalize, stock_level
from .run import load_tables


def reconcile(tables: dict, start: str, end: str) -> dict:
    t = normalize(tables)
    ws, rs, mv = t["wholesale_shipment"], t["retail_sale"], t["inventory_movement"]
    own, units = t["fleet_ownership"], t["equipment_unit"]
    hist = historical_receipts(t, start)
    out, ok = {}, {}

    # money: wholesale split, retail separate (never added together)
    total_ws = ws.invoice_usd.sum()
    hist_usd, in_period = ws[hist].invoice_usd.sum(), in_period_wholesale_usd(tables, start, end)
    out["wholesale"] = {"shipments": len(ws), "historical_receipts": int(hist.sum()),
                        "historical_receipts_usd": str(hist_usd), "in_period_usd": str(in_period),
                        "all_invoices_usd": str(total_ws)}
    ok["wholesale_split"] = hist_usd + in_period == total_ws
    out["retail"] = {"sales": len(rs), "net_usd": str(rs.retail_usd.sum()),
                     "discount_usd": str(rs.discount_usd.sum()),
                     "gross_usd": str(rs.retail_usd.sum() + rs.discount_usd.sum()),
                     "financed_share": round(float(rs.finance_flag.mean()), 4)}
    ok["one_sale_per_unit"] = rs.unit_id.is_unique

    # units: every unit that entered dealer stock (opening or receipt) is sold, written off or still in stock
    adjusted = int((mv.event_type == "adjustment").sum())
    stock_end = int(stock_level(t, end).sum())
    entered = int(mv.event_type.isin(["opening", "receipt"]).sum())
    out["units"] = {"entered_stock": entered, "shipped": len(ws), "sold": len(rs), "adjusted": adjusted,
                    "in_stock_at_end": stock_end, "by_origin": units.origin.value_counts().to_dict()}
    ok["unit_conservation"] = entered == len(rs) + adjusted + stock_end
    # every new unit has exactly one in-period shipment; opening stock has at most one (C0.1)
    new_units = set(units.unit_id[units.origin == "new"])
    ok["new_units_shipped_once"] = set(ws.unit_id[~hist]) == new_units and ws.unit_id[~hist].is_unique

    # portfolio ledger over history: opening + receipts - retail - adjustments = closing; transfers net 0
    led = {k: int((mv.event_type == k).sum()) for k in ("opening", "receipt", "retail", "transfer", "adjustment")}
    out["ledger"] = led | {"closing": stock_end}
    ok["portfolio_ledger"] = led["opening"] + led["receipt"] - led["retail"] - led["adjustment"] == stock_end
    tr = mv[mv.event_type == "transfer"]
    ok["transfers_paired"] = bool(tr.from_dealer_id.notna().all() and tr.to_dealer_id.notna().all())

    # last weekly snapshot equals the movement ledger at that date, per dealer
    snap = t["inventory_snapshot"]
    last = snap.snapshot_date.max()
    a = snap[snap.snapshot_date == last].groupby("dealer_id").size()
    b = stock_level(t, last).groupby(level="dealer_id").sum()
    diff = a.sub(b, fill_value=0)
    out["snapshot_vs_ledger"] = {"date": str(last.date()), "units_snapshot": int(a.sum()),
                                 "units_ledger": int(b.sum()), "dealers_differing": int((diff != 0).sum())}
    ok["snapshot_equals_ledger"] = bool((diff == 0).all())

    # ownership: each sale opens one interval; at most one open interval per unit
    new_own = own[own.acquisition_type == "new_retail"]
    open_iv = own[own.end_date.isna()]
    out["ownership"] = {"intervals": len(own), "new_retail": len(new_own), "open": len(open_iv),
                        "closed_by_trade_in": int(own.end_date.notna().sum()),
                        "legacy_opening": int((own.acquisition_type == "legacy_opening").sum())}
    ok["sale_opens_one_ownership"] = len(new_own) == len(rs) and set(new_own.unit_id) == set(rs.unit_id)
    ok["one_open_interval_per_unit"] = open_iv.unit_id.is_unique
    ok["ownership_count_identity"] = len(open_iv) == len(own) - int(own.end_date.notna().sum())
    out["identities"] = {k: bool(v) for k, v in ok.items()}
    out["passed"] = all(ok.values())
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data-dir", type=Path, required=True)
    ap.add_argument("--report", type=Path)
    a = ap.parse_args(argv)
    man = json.loads((a.data_dir / "manifest.json").read_text())
    rep = {"build_id": man.get("build_id")} | reconcile(load_tables(a.data_dir), man["history_start"], man["history_end"])
    if a.report:
        a.report.parent.mkdir(parents=True, exist_ok=True)
        a.report.write_text(json.dumps(rep, indent=1) + "\n")
    print(json.dumps({"build_id": rep["build_id"], "passed": rep["passed"],
                      "failed": [k for k, v in rep["identities"].items() if not v]}))
    return 0 if rep["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
