"""Verify candidate datasets and model artifact folders without trusting implementation reports."""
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


def verify_checksum_file(root: Path) -> list[str]:
    sums = root / "SHA256SUMS"
    if not sums.exists():
        raise SystemExit(f"missing SHA256SUMS: {root}")
    bad = []
    covered = set()
    for line in sums.read_text().splitlines():
        if not line.strip():
            continue
        parts = line.split("  ", 1)
        if len(parts) != 2:
            bad.append("malformed checksum line")
            continue
        expected, rel = parts
        covered.add(rel)
        path = root / rel
        if not path.exists():
            bad.append(f"{rel}: missing")
        elif sha256(path) != expected:
            bad.append(f"{rel}: checksum mismatch")
    return bad


def verify_package(root: Path) -> dict:
    bad = verify_checksum_file(root)
    package = root / "PACKAGE_MANIFEST.json"
    bronze = root / "bronze" / "manifest.json"
    if not package.exists() or not bronze.exists():
        bad.append("missing PACKAGE_MANIFEST.json or bronze/manifest.json")
        raise SystemExit("\n".join(bad))
    pm = json.loads(package.read_text())
    bm = json.loads(bronze.read_text())
    if pm.get("build_id") != bm.get("build_id"):
        bad.append("package build_id differs from bronze build_id")
    if pm.get("schema_version") != "data-contract-v2":
        bad.append("package is not data-contract-v2")
    if pm.get("config_sha256") != bm.get("config_sha256"):
        bad.append("package config_sha256 differs from bronze manifest")
    integrity = root / "INTEGRITY_MANIFEST.json"
    if integrity.exists():
        im = json.loads(integrity.read_text())
        if im.get("build_id") != pm.get("build_id") or im.get("schema_version") != pm.get("schema_version"):
            bad.append("integrity manifest compatibility mismatch")
    if bad:
        raise SystemExit("\n".join(bad))
    return {"kind": "dataset-package", "build_id": pm["build_id"],
            "schema_version": pm["schema_version"], "sha256sums_sha256": sha256(root / "SHA256SUMS")}


def verify_model(root: Path) -> dict:
    bad = verify_checksum_file(root)
    card = root / "card.json"
    if not card.exists():
        raise SystemExit("missing model card.json")
    ca = json.loads(card.read_text())
    compatible = ca.get("compatible_data_build_ids")
    if not isinstance(compatible, list) or not compatible:
        bad.append("model card has no compatible_data_build_ids")
    elif ca.get("data_build_id") not in compatible:
        bad.append("model data_build_id is not in compatible_data_build_ids")
    if bad:
        raise SystemExit("\n".join(bad))
    return {"kind": "model", "model_id": ca.get("model_id"),
            "data_build_id": ca.get("data_build_id"), "compatible_data_build_ids": compatible,
            "sha256sums_sha256": sha256(root / "SHA256SUMS")}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", required=True, type=Path)
    ap.add_argument("--kind", choices=["package", "model"], required=True)
    args = ap.parse_args(argv)
    result = verify_package(args.root) if args.kind == "package" else verify_model(args.root)
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
