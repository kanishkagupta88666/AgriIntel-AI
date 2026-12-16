"""Assemble a publication-candidate package for independent verification. Local only: no upload, no active.json change.

    python -m pipelines.gold.package_candidate --bronze DIR --warehouse FILE --out PACKAGE_DIR --evidence FILE [--evidence FILE ...] [--report FILE]

Layout: bronze/*.parquet + manifest.json, warehouse.duckdb, config.json, DATA_DICTIONARY.md/json, evidence/*, SHA256SUMS (every file),
PACKAGE_MANIFEST.json. The package lives outside gold/, so it cannot be served by the application until a reviewed publish.
"""
import argparse
import hashlib
import json
import shutil
from pathlib import Path

import duckdb


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main(a):
    m = json.loads((a.bronze / "manifest.json").read_text())
    out = a.out / m["build_id"]
    shutil.rmtree(out, ignore_errors=True)
    (out / "bronze").mkdir(parents=True)
    (out / "evidence").mkdir()
    for p in a.bronze.glob("*.parquet"):
        shutil.copy2(p, out / "bronze" / p.name)
    shutil.copy2(a.bronze / "manifest.json", out / "bronze" / "manifest.json")
    shutil.copy2(a.warehouse, out / "warehouse.duckdb")
    (out / "config.json").write_text(json.dumps(m["config"], indent=2))
    for p in a.evidence:
        shutil.copy2(p, out / "evidence" / p.name)
    if a.report:
        shutil.copy2(a.report, out / "evidence" / a.report.name)
    for p in a.extra:
        shutil.copy2(p, out)
    con = duckdb.connect(str(out / "warehouse.duckdb"), read_only=True)
    wh_rows = {t: con.execute(f'SELECT count(*) FROM "{t}"').fetchone()[0] for (t,) in con.execute("SHOW TABLES").fetchall()}
    con.close()
    bronze_rows = {n: e["rows"] for n, e in m["tables"].items()}
    ok = all(wh_rows.get(n) == r for n, r in bronze_rows.items())
    files = sorted(p for p in out.rglob("*") if p.is_file() and p.name not in ("SHA256SUMS", "INTEGRITY_MANIFEST.json"))
    (out / "PACKAGE_MANIFEST.json").write_text(json.dumps({
        "build_id": m["build_id"], "generator_version": m["generator_version"], "schema_version": "data-contract-v2", "seed": m["seed"], "profile": m["profile"], "source_kind": "synthetic",
        "status": "candidate: not published, not activated, not independently verified", "history": [m["history_start"], m["history_end"]], "tables": len(bronze_rows), "bronze_rows": sum(bronze_rows.values()),
        "bronze_bytes": m["total_bytes"], "warehouse_bytes": (out / "warehouse.duckdb").stat().st_size, "warehouse_rows_match_bronze": ok, "config_sha256": m["config_sha256"],
        "integrity_manifest": "INTEGRITY_MANIFEST.json", "files": len(files) + 3, "checksums": "SHA256SUMS (sha256sum -c SHA256SUMS from the package directory)"}, indent=2))
    protected = [*files, out / "PACKAGE_MANIFEST.json"]
    (out / "INTEGRITY_MANIFEST.json").write_text(json.dumps({
        "build_id": m["build_id"], "schema_version": "data-contract-v2",
        "config_sha256": m["config_sha256"], "artifacts":
        {str(p.relative_to(out)): sha(p) for p in protected}}, indent=2))
    covered = [*protected, out / "INTEGRITY_MANIFEST.json"]
    (out / "SHA256SUMS").write_text("".join(f"{sha(p)}  {p.relative_to(out)}\n" for p in sorted(covered, key=lambda p: str(p.relative_to(out)))))
    print(out, "rows match" if ok else "ROW MISMATCH", f"{sum(p.stat().st_size for p in files) / 1e6:.1f} MB")
    return 0 if ok else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--bronze", type=Path, required=True)
    ap.add_argument("--warehouse", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--evidence", type=Path, action="append", default=[])
    ap.add_argument("--extra", type=Path, action="append", default=[])
    ap.add_argument("--report", type=Path)
    raise SystemExit(main(ap.parse_args()))
