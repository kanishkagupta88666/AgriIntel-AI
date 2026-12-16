import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def write_sums(root: Path, files):
    for rel in files:
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
    import hashlib
    lines = []
    for rel in sorted(files):
        p = root / rel
        lines.append(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {rel}")
    (root / "SHA256SUMS").write_text("\n".join(lines) + "\n")


def make_package(tmp_path):
    root = tmp_path / "package"
    (root / "bronze").mkdir(parents=True)
    (root / "warehouse.duckdb").write_bytes(b"warehouse")
    (root / "bronze" / "manifest.json").write_text(json.dumps({
        "build_id": "syn-test-v2", "config_sha256": "abc", "tables": {}
    }))
    (root / "PACKAGE_MANIFEST.json").write_text(json.dumps({
        "build_id": "syn-test-v2", "schema_version": "data-contract-v2", "config_sha256": "abc"
    }))
    (root / "INTEGRITY_MANIFEST.json").write_text(json.dumps({
        "build_id": "syn-test-v2", "schema_version": "data-contract-v2"
    }))
    write_sums(root, ["PACKAGE_MANIFEST.json", "INTEGRITY_MANIFEST.json",
                      "bronze/manifest.json", "warehouse.duckdb"])
    return root


def run(script_args):
    return subprocess.run([sys.executable, "scripts/verify_artifact_integrity.py", *script_args],
                          cwd=ROOT, capture_output=True, text=True)


def test_package_integrity_accepts_consistent_files(tmp_path):
    root = make_package(tmp_path)
    r = run(["--kind", "package", "--root", str(root)])
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout)["schema_version"] == "data-contract-v2"


def test_package_integrity_detects_tampered_evidence(tmp_path):
    root = make_package(tmp_path)
    (root / "warehouse.duckdb").write_bytes(b"tampered")
    r = run(["--kind", "package", "--root", str(root)])
    assert r.returncode != 0
    assert "checksum mismatch" in r.stderr


def test_package_integrity_detects_manifest_build_mismatch(tmp_path):
    root = make_package(tmp_path)
    pm = root / "PACKAGE_MANIFEST.json"
    pm.write_text(json.dumps({"build_id": "wrong", "schema_version": "data-contract-v2", "config_sha256": "abc"}))
    write_sums(root, ["PACKAGE_MANIFEST.json", "INTEGRITY_MANIFEST.json",
                      "bronze/manifest.json", "warehouse.duckdb"])
    r = run(["--kind", "package", "--root", str(root)])
    assert r.returncode != 0
    assert "build_id" in r.stderr


def test_model_integrity_detects_compatibility_tamper(tmp_path):
    root = tmp_path / "model"
    root.mkdir()
    (root / "card.json").write_text(json.dumps({
        "model_id": "risk-test", "data_build_id": "syn-test-v2",
        "compatible_data_build_ids": ["other-build"]
    }))
    (root / "model.joblib").write_bytes(b"model")
    write_sums(root, ["card.json", "model.joblib"])
    r = run(["--kind", "model", "--root", str(root)])
    assert r.returncode != 0
    assert "compatible_data_build_ids" in r.stderr


def test_missing_compatibility_is_a_controlled_rejection(tmp_path):
    (tmp_path / "card.json").write_text(json.dumps({"model_id": "policy", "data_build_id": "syn"}))
    write_sums(tmp_path, ["card.json"])
    result = run(["--kind", "model", "--root", str(tmp_path)])
    assert result.returncode != 0
    assert "no compatible_data_build_ids" in result.stderr
    assert "Traceback" not in result.stderr
