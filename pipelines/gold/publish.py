"""Publish a validated synthetic Bronze build as an immutable DuckDB snapshot (C1, C2).

    python -m pipelines.gold.publish --bronze data/bronze/synthetic/dev

Steps: run the independent validator (must exit 0), load every Parquet table into a staging
`warehouse.duckdb`, add `wholesale_shipment.is_historical_receipt`, reconcile row counts, make the
files read-only, move the folder into `gold/<data_build_id>/` and replace `gold/active.json` in one
step. A published build ID is never overwritten; a correction is a new build.

All rows are SYNTHETIC. Nothing here reads or writes outside the data root.
"""
import argparse
import json
import os
import resource
import shutil
import stat
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import pyarrow.parquet as pq

from database import paths

POINTER_KEYS = ("data_build_id", "as_of_date", "risk_model_id", "forecast_model_id", "index_id", "published_at")


class PublishError(RuntimeError):
    pass


def validate_bronze(bronze: Path) -> None:
    """Fail closed unless the independent validator passes with its default limits."""
    r = subprocess.run([sys.executable, "-m", "validation.run", "--data-dir", str(bronze)],
                       cwd=paths.CHECKOUT_ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        raise PublishError(f"validation failed (exit {r.returncode}); nothing published:\n{r.stdout[-1500:]}")


def merge_pointer(pointer_path: Path, build_id: str, as_of: str) -> dict:
    """New pointer. Model and index IDs survive only if they belong to the same data build."""
    old = json.loads(pointer_path.read_text()) if pointer_path.exists() else {}
    keep = old.get("data_build_id") == build_id
    return {"data_build_id": build_id, "as_of_date": as_of,
            "risk_model_id": old.get("risk_model_id") if keep else None,
            "forecast_model_id": old.get("forecast_model_id") if keep else None,
            "index_id": old.get("index_id") if keep else None,
            "published_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}


def _read_only(path: Path) -> None:
    path.chmod(path.stat().st_mode & ~(stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH))


def _build_warehouse(db_path: Path, bronze: Path, manifest: dict) -> dict:
    tables = sorted(p.stem for p in bronze.glob("*.parquet"))
    expected = {t: pq.read_metadata(bronze / f"{t}.parquet").num_rows for t in tables}
    con = duckdb.connect(str(db_path))
    try:
        for t in tables:
            con.execute(f'CREATE TABLE "{t}" AS SELECT * FROM read_parquet(?)', [str(bronze / f"{t}.parquet")])
        # C0.1: the pre-history receipt of opening stock supplies an acquisition date; it is not in-period wholesale.
        con.execute("ALTER TABLE wholesale_shipment ADD COLUMN is_historical_receipt BOOLEAN")
        con.execute("UPDATE wholesale_shipment SET is_historical_receipt = (received_on < CAST(? AS DATE))",
                    [manifest["history_start"]])
        con.execute("""CREATE TABLE build_info AS SELECT ? AS data_build_id, CAST(? AS DATE) AS as_of_date,
                       ? AS source_kind, ? AS generator_version, CAST(? AS DATE) AS history_start,
                       CAST(? AS INTEGER) AS forecast_horizon_months""",
                    [manifest["build_id"], manifest["history_end"], manifest["source_kind"],
                     manifest["generator_version"], manifest["history_start"], manifest["forecast_horizon_months"]])
        got = {t: con.execute(f'SELECT count(*) FROM "{t}"').fetchone()[0] for t in tables}
        if got != expected or any(manifest["tables"][t]["rows"] != n for t, n in got.items()):
            raise PublishError(f"row counts differ from Parquet/manifest: {got} vs {expected}")
        con.execute("CHECKPOINT")
    finally:
        con.close()
    return got


def publish(bronze: Path, root: Path | None = None) -> dict:
    t0 = time.perf_counter()
    bronze = Path(bronze)
    root = Path(root) if root else paths.data_root()
    manifest = json.loads((bronze / "manifest.json").read_text())
    build_id = manifest["build_id"]
    gold = root / "gold"
    final = gold / build_id
    if final.exists():
        raise PublishError(f"{build_id} is already published; published builds are immutable (make a new build)")
    validate_bronze(bronze)
    gold.mkdir(parents=True, exist_ok=True)
    staging = gold / f".staging-{build_id}-{os.getpid()}"
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir()
    try:
        counts = _build_warehouse(staging / "warehouse.duckdb", bronze, manifest)
        wh_bytes = (staging / "warehouse.duckdb").stat().st_size
        build_s = time.perf_counter() - t0
        record = {**manifest, "gold": {
            "layer": "gold", "source_bronze": f"bronze/synthetic/{manifest['profile']}", "warehouse_bytes": wh_bytes, "row_counts": counts,
            "total_rows": sum(counts.values()), "build_seconds": round(build_s, 2),
            "peak_rss_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
                                 / (1024 * 1024 if sys.platform == "darwin" else 1024), 1),
            "duckdb_version": duckdb.__version__, "validated_by": "validation.run (exit 0, default limits)",
            "published_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}}
        (staging / "manifest.json").write_text(json.dumps(record, indent=2, default=str))
        for f in staging.iterdir():
            _read_only(f)
        os.replace(staging, final)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    pointer = merge_pointer(gold / "active.json", build_id, manifest["history_end"])
    tmp = gold / ".active.json.tmp"
    tmp.write_text(json.dumps(pointer, indent=2))
    os.replace(tmp, gold / "active.json")
    return {"data_build_id": build_id, **record["gold"], "final_dir": str(final)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--bronze", required=True, type=Path)
    ap.add_argument("--root", type=Path, help="default: AGRIINTEL_DATA_ROOT, else ./data")
    a = ap.parse_args(argv)
    try:
        r = publish(a.bronze, a.root)
    except PublishError as e:
        print(f"NOT PUBLISHED: {e}", file=sys.stderr)
        return 1
    print(json.dumps({k: r[k] for k in ("data_build_id", "total_rows", "warehouse_bytes", "build_seconds", "peak_rss_mb", "final_dir")}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
