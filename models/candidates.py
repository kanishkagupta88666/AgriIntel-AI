"""Approved candidate datasets: verify the package, then read its warehouse read-only. All data is SYNTHETIC.

A candidate is named explicitly (config/models.json). The shared `gold/active.json` is never read or written here.
"""
import hashlib
import json
from pathlib import Path

import duckdb
import pandas as pd

from database import paths

CONFIG = json.loads((Path(__file__).resolve().parents[1] / "config" / "models.json").read_text())


class CandidateError(RuntimeError):
    pass


def package_dir(build_id: str, root: Path | None = None) -> Path:
    return (root or paths.data_root()) / CONFIG["candidates_dir"] / build_id


def verify(build_id: str, root: Path | None = None) -> dict:
    """Every file in SHA256SUMS matches, and the package declares this build and schema data-contract-v2. Raises otherwise."""
    d = package_dir(build_id, root)
    sums = d / "SHA256SUMS"
    if not sums.exists():
        raise CandidateError(f"no candidate package at {d}")
    listed = dict(reversed(line.split("  ", 1)) for line in sums.read_text().splitlines() if line)
    for rel, expected in listed.items():
        h = hashlib.sha256()
        with (d / rel).open("rb") as f:
            for block in iter(lambda: f.read(1 << 20), b""):
                h.update(block)
        if h.hexdigest() != expected:
            raise CandidateError(f"checksum mismatch: {build_id}/{rel}")
    for required in ("warehouse.duckdb", "bronze/manifest.json"):
        if required not in listed:
            raise CandidateError(f"{required} is not covered by SHA256SUMS")
    if "INTEGRITY_MANIFEST.json" not in listed:
        raise CandidateError("INTEGRITY_MANIFEST.json is not covered by SHA256SUMS")
    # PACKAGE_MANIFEST.json is written after SHA256SUMS in the approved packages, so it is cross-checked against the checksummed manifest
    m = json.loads((d / "PACKAGE_MANIFEST.json").read_text())
    bronze = json.loads((d / "bronze" / "manifest.json").read_text())
    if not (m["build_id"] == bronze["build_id"] == build_id and m["schema_version"] == CONFIG["schema_version"] and m["config_sha256"] == bronze["config_sha256"]):
        raise CandidateError(f"package declares {m['build_id']} / {m['schema_version']}, bronze manifest {bronze['build_id']}")
    integrity = json.loads((d / "INTEGRITY_MANIFEST.json").read_text())
    if integrity.get("build_id") != build_id or integrity.get("schema_version") != m["schema_version"] or integrity.get("config_sha256") != m["config_sha256"]:
        raise CandidateError("integrity manifest is incompatible with the package")
    artifacts = integrity.get("artifacts", {})
    mismatch = [rel for rel, expected in artifacts.items()
                if rel not in listed or listed[rel] != expected]
    if mismatch:
        raise CandidateError(f"integrity manifest differs from SHA256SUMS: {mismatch}")
    con = duckdb.connect(str(d / "warehouse.duckdb"), read_only=True)
    try:
        short = [n for n, e in bronze["tables"].items() if con.execute(f'SELECT count(*) FROM "{n}"').fetchone()[0] != e["rows"]]
    finally:
        con.close()
    if short:
        raise CandidateError(f"warehouse row counts differ from the Bronze manifest: {short}")
    return {"build_id": build_id, "files_verified": len(listed), "schema_version": m["schema_version"],
            "sha256sums_sha256": hashlib.sha256(sums.read_bytes()).hexdigest(), "history": m["history"], "package_manifest_checksummed": "PACKAGE_MANIFEST.json" in listed}


def read_warehouse(db: Path) -> tuple[dict, dict]:
    """All tables: DECIMAL money as float, dates as datetime64[ns]."""
    con = duckdb.connect(str(db), read_only=True)
    try:
        tables = {}
        for (name,) in con.execute("SHOW TABLES").fetchall():
            if name == "build_info":
                continue
            cols = con.execute(f"DESCRIBE \"{name}\"").fetchall()
            select = ", ".join(f'CAST("{c[0]}" AS DOUBLE) AS "{c[0]}"' if c[1].startswith("DECIMAL") else f'"{c[0]}"' for c in cols)
            df = con.execute(f'SELECT {select} FROM "{name}"').df()
            for c in cols:
                if c[1] == "DATE":
                    df[c[0]] = pd.to_datetime(df[c[0]]).astype("datetime64[ns]")
            tables[name] = df
        build_id, as_of = con.execute("SELECT data_build_id, as_of_date FROM build_info").fetchone()
    finally:
        con.close()
    return tables, {"data_build_id": build_id, "as_of_date": pd.Timestamp(as_of)}


def verify_model_folder(model_dir: Path, active_build_id: str) -> dict:
    """Verify model artifacts and card compatibility before every service load."""
    sums = model_dir / "SHA256SUMS"
    card_path = model_dir / "card.json"
    if not sums.exists() or not card_path.exists():
        raise CandidateError(f"incomplete model artifact folder: {model_dir}")
    listed = dict(reversed(line.split("  ", 1)) for line in sums.read_text().splitlines() if line)
    for rel, expected in listed.items():
        p = model_dir / rel
        if not p.exists() or hashlib.sha256(p.read_bytes()).hexdigest() != expected:
            raise CandidateError(f"model checksum mismatch: {model_dir.name}/{rel}")
    card = json.loads(card_path.read_text())
    compatible = card.get("compatible_data_build_ids", [])
    if card.get("data_build_id") != active_build_id or active_build_id not in compatible:
        raise CandidateError(f"model {card.get('model_id')} incompatible with data build {active_build_id}")
    integrity = model_dir / "INTEGRITY_MANIFEST.json"
    if integrity.exists():
        im = json.loads(integrity.read_text())
        if im.get("data_build_id") != active_build_id or im.get("model_id") != card.get("model_id"):
            raise CandidateError("model integrity manifest incompatible with card")
        mismatch = [rel for rel, expected in im.get("artifacts", {}).items()
                    if rel not in listed or listed[rel] != expected]
        if mismatch:
            raise CandidateError(f"model integrity manifest differs from SHA256SUMS: {mismatch}")
    return {"model_id": card.get("model_id"), "data_build_id": active_build_id,
            "compatible_data_build_ids": compatible}


def load(build_id: str, root: Path | None = None) -> tuple[dict, dict]:
    check = verify(build_id, root)
    tables, info = read_warehouse(package_dir(build_id, root) / "warehouse.duckdb")
    if info["data_build_id"] != build_id:
        raise CandidateError(f"warehouse says {info['data_build_id']}, package says {build_id}")
    return tables, info | {"checksums": check}
