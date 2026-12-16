"""CLI: python -m validation.run --data-dir DIR [--report PATH]

DIR contains <table>.parquet files or <table>/ Parquet directories and optionally
manifest.json (history_start, history_end, inventory_age_basis, forecast_horizon_months). Exit code 1 on any failure.
"""
import argparse
import json
import sys
import time
from dataclasses import asdict
from pathlib import Path

import pandas as pd

from .checks import failed, run_all
from .schema import FORECAST_HORIZON_MONTHS, HISTORY_END, MAX_SAME_DAY_TRANSFER_SALES, HISTORY_START, TABLES


def load_tables(data_dir: Path) -> dict:
    tables = {}
    for name in TABLES:
        for p in (data_dir / f"{name}.parquet", data_dir / name):
            if p.exists():
                tables[name] = pd.read_parquet(p)
                break
    return tables


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data-dir", required=True, type=Path)
    ap.add_argument("--report", type=Path)
    ap.add_argument("--history-start")
    ap.add_argument("--history-end")
    ap.add_argument("--age-basis", choices=["dealer", "original"])
    ap.add_argument("--max-same-day-transfer-share", type=float, default=MAX_SAME_DAY_TRANSFER_SALES,
                    help="simulation-quality limit (C0.3); deliberately not read from the manifest")
    ap.add_argument("--schema-version", choices=["v1", "data-contract-v2"], default=None)
    ap.add_argument("--strict-v2", action="store_true",
                    help="require every mandatory data-contract-v2 table and populated capability field")
    a = ap.parse_args(argv)

    manifest_path = a.data_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    t0 = time.perf_counter()
    tables = load_tables(a.data_dir)
    load_s = time.perf_counter() - t0
    package_manifest_path = a.data_dir.parent / "PACKAGE_MANIFEST.json"
    package_manifest = json.loads(package_manifest_path.read_text()) if package_manifest_path.exists() else {}
    declared_schema = a.schema_version or manifest.get("schema_version") or package_manifest.get("schema_version")
    strict_v2 = a.strict_v2 or declared_schema == "data-contract-v2"
    results = run_all(tables,
                      a.history_start or manifest.get("history_start", HISTORY_START),
                      a.history_end or manifest.get("history_end", HISTORY_END),
                      a.age_basis or manifest.get("inventory_age_basis"),
                      manifest.get("forecast_horizon_months", FORECAST_HORIZON_MONTHS),
                      a.max_same_day_transfer_share,
                      strict_v2=strict_v2,
                      manifest_schema_version=declared_schema)
    elapsed = time.perf_counter() - t0
    fails = failed(results)
    report = {
        "data_dir": str(a.data_dir), "build_id": manifest.get("build_id"),
        "manifest_found": bool(manifest), "row_counts": {k: len(v) for k, v in tables.items()},
        "load_seconds": round(load_s, 3), "total_seconds": round(elapsed, 3),
        "summary": {s: sum(r.status == s for r in results) for s in ("pass", "fail", "warn", "skip")},
        "passed": not fails, "results": [asdict(r) for r in results],
    }
    if a.report:
        a.report.parent.mkdir(parents=True, exist_ok=True)
        a.report.write_text(json.dumps(report, indent=2, default=str))
    print(json.dumps(report["summary"]), f"elapsed={elapsed:.2f}s")
    for r in results:
        if r.status in ("fail", "warn"):
            print(f"{r.status.upper():5} {r.check}: {r.n_violations} {r.message}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
