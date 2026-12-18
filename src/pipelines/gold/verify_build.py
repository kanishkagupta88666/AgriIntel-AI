"""Verify a Bronze build against its manifest and optionally against a second build of the same config (determinism).

    python -m pipelines.gold.verify_build --data-dir DIR [--compare DIR2] [--out FILE]

Checks: every manifest table exists; rows, bytes and SHA-256 equal the file; no unlisted Parquet file; and, with --compare, that
two independently generated builds have identical table hashes (the manifest's timestamp, timing and memory fields are expected to differ).
"""
import argparse
import hashlib
import json
from pathlib import Path

import pyarrow.parquet as pq


def verify(d: Path) -> dict:
    m = json.loads((d / "manifest.json").read_text())
    bad, files = [], {p.name for p in d.glob("*.parquet")}
    for name, e in m["tables"].items():
        p = d / f"{name}.parquet"
        if not p.exists():
            bad.append(f"{name}: missing")
            continue
        if hashlib.sha256(p.read_bytes()).hexdigest() != e["sha256"]:
            bad.append(f"{name}: sha256 differs")
        if p.stat().st_size != e["bytes"] or pq.read_metadata(p).num_rows != e["rows"]:
            bad.append(f"{name}: bytes or rows differ")
        files.discard(p.name)
    bad += [f"{f}: not in manifest" for f in sorted(files)]
    return {"build_id": m["build_id"], "tables": len(m["tables"]), "rows": m["total_rows"], "bytes": m["total_bytes"], "manifest_matches_files": not bad, "problems": bad}


def compare(a: Path, b: Path) -> dict:
    ma, mb = (json.loads((x / "manifest.json").read_text()) for x in (a, b))
    diff = [n for n in ma["tables"] if ma["tables"][n]["sha256"] != mb["tables"].get(n, {}).get("sha256")]
    return {"same_build_id": ma["build_id"] == mb["build_id"], "same_config_sha256": ma["config_sha256"] == mb["config_sha256"], "tables_compared": len(ma["tables"]), "tables_with_different_hash": diff, "identical": not diff and ma["build_id"] == mb["build_id"]}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data-dir", type=Path, required=True)
    ap.add_argument("--compare", type=Path)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    r = {"verify": verify(a.data_dir)}
    if a.compare:
        r["verify_second"] = verify(a.compare)
        r["determinism"] = compare(a.data_dir, a.compare)
    print(json.dumps(r, indent=2))
    if a.out:
        a.out.write_text(json.dumps(r, indent=2))
    raise SystemExit(0 if r["verify"]["manifest_matches_files"] and r.get("determinism", {"identical": True})["identical"] else 1)
