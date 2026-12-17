"""Verify a private local or downloaded synthetic dataset release bundle."""
import argparse
import hashlib
import json
from pathlib import Path


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--release-dir", required=True, type=Path)
    ap.add_argument("--manifest", default="manifest.json")
    ap.add_argument("--checksums", default="SHA256SUMS")
    args = ap.parse_args(argv)
    root = args.release_dir
    manifest_path = root / args.manifest
    sums_path = root / args.checksums
    if not manifest_path.exists():
        raise SystemExit(f"missing manifest: {manifest_path}")
    if not sums_path.exists():
        raise SystemExit(f"missing checksums: {sums_path}")

    manifest = json.loads(manifest_path.read_text())
    required = ("data_build_id", "schema_version", "generator_commit",
                "warehouse", "parquet_bundle", "validation_report",
                "reconciliation_report", "data_dictionary")
    missing = [k for k in required if k not in manifest]
    if missing:
        raise SystemExit(f"manifest missing required fields: {missing}")

    expected = {}
    for line in sums_path.read_text().splitlines():
        if not line.strip():
            continue
        digest, name = line.split(None, 1)
        expected[name.strip()] = digest
    bad = []
    for name, digest in expected.items():
        path = root / name
        if not path.exists():
            bad.append(f"{name}: missing")
        elif sha256(path) != digest:
            bad.append(f"{name}: checksum mismatch")
    if bad:
        raise SystemExit("\n".join(bad))
    print(json.dumps({
        "data_build_id": manifest["data_build_id"],
        "schema_version": manifest["schema_version"],
        "generator_commit": manifest["generator_commit"],
        "verified_files": len(expected),
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
