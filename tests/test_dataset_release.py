import hashlib
import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_dataset_release_verifier_accepts_a_valid_bundle(tmp_path):
    payload = tmp_path / "warehouse.duckdb"
    payload.write_bytes(b"synthetic warehouse")
    digest = hashlib.sha256(payload.read_bytes()).hexdigest()
    (tmp_path / "SHA256SUMS").write_text(f"{digest}  warehouse.duckdb\n")
    (tmp_path / "manifest.json").write_text(json.dumps({
        "data_build_id": "syn-test",
        "schema_version": "data-contract-v2",
        "generator_commit": "abc123",
        "warehouse": "warehouse.duckdb",
        "parquet_bundle": "data.parquet.zip",
        "validation_report": "validation.json",
        "reconciliation_report": "reconciliation.json",
        "data_dictionary": "DATA_DICTIONARY.md",
    }))
    r = subprocess.run([sys.executable, "scripts/verify_dataset_release.py",
                        "--release-dir", str(tmp_path)], cwd=ROOT,
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout)["verified_files"] == 1
