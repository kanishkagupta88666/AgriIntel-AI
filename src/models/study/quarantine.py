"""Seal or rehearse an isolated candidate. Never touches the shared pointer."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from models.study.package import ROOT, ANCHOR
from models.study.remediation import write
from pipelines.gold.package_candidate import sha
from services.integrity import BUILD, PIN, verify

RELEASE = ANCHOR.with_name("remediation_digest.json")


def inventory(folder):
    return "".join(
        f"{sha(f)}  {f.relative_to(folder)}\n"
        for f in sorted(folder.rglob("*"))
        if f.is_file() and f != folder / "SHA256SUMS"
    )


def seal(stage):
    a = json.loads((stage / "gold/active.json").read_text())
    verify(a, stage)
    with tempfile.TemporaryDirectory(dir=stage.parent) as temp:
        pkg = Path(temp) / "package"
        pkg.mkdir()
        for name in ["models", "marts", "evidence"]:
            shutil.copytree(stage / name, pkg / name)
        shutil.copy(PIN, pkg / PIN.name)
        shutil.copy(ROOT / "docs/ml/ML_REMEDIATION.md", pkg / "ML_REMEDIATION.md")
        write(pkg / "preview_pointer.json", a)
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        write(
            pkg / "PACKAGE_MANIFEST.json",
            dict(
                data_build_id=BUILD,
                source_kind="synthetic",
                schema_version="data-contract-v2",
                code_commit=commit,
                source=json.loads(ANCHOR.read_text()),
                status="NOT APPROVED",
                mart=next((pkg / "marts").iterdir()).name,
                dependencies=a,
            ),
        )
        (pkg / "SHA256SUMS").write_text(inventory(pkg))
        digest = sha(pkg / "SHA256SUMS")
        dest = stage.parent / f"s42-v2-{digest[:12]}"
        if dest.exists():
            raise FileExistsError(dest)
        pkg.rename(dest)
        for f in dest.rglob("*"):
            f.chmod(0o555 if f.is_dir() else 0o444)
        dest.chmod(0o555)
        write(RELEASE, dict(package=dest.name, sha256sums_sha256=digest, code_commit=commit))
        print(dest)


def rehearse(pkg, warehouse):
    anchor = json.loads(RELEASE.read_text())
    if sha(pkg / "SHA256SUMS") != anchor["sha256sums_sha256"] or inventory(pkg) != (pkg / "SHA256SUMS").read_text():
        raise ValueError("candidate digest mismatch")
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        for name in ["models", "marts"]:
            shutil.copytree(pkg / name, root / name)
        gold = root / "gold" / BUILD
        gold.mkdir(parents=True)
        (gold / "warehouse.duckdb").symlink_to(warehouse.resolve(strict=True))
        pointer = gold.parent / "active.json"
        previous = {"data_build_id": BUILD, "status": "isolated warehouse only"}
        write(pointer, previous)
        backup = pointer.read_bytes()
        a = json.loads((pkg / "preview_pointer.json").read_text())
        verify(a, root)
        try:
            write(root / "pending", a)
            os.replace(root / "pending", pointer)
            subprocess.run(
                [os.sys.executable, "-m", "pytest", "-q", "tests/services/test_candidate_gate.py"],
                cwd=ROOT,
                env=dict(os.environ, ML_PREVIEW=str(root)),
                check=True,
            )
        finally:
            (root / "restore").write_bytes(backup)
            os.replace(root / "restore", pointer)
            assert pointer.read_bytes() == backup
            print("Isolated rollback verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--seal", action="store_true")
    group.add_argument("--warehouse", type=Path)
    args = parser.parse_args()
    if args.seal:
        seal(args.folder)
    else:
        rehearse(args.folder, args.warehouse)
