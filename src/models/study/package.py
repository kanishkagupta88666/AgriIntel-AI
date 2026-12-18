"""Immutable model-candidate package: served artifacts, preprocessing, study models, evidence, documents and checksums.

    python -m models.study.package            build (refuses to overwrite)
    python -m models.study.package --verify DIR

Integrity without a circular checksum: SHA256SUMS covers every file including PACKAGE_MANIFEST.json, and the digest of
SHA256SUMS itself is written outside the package, to artifacts/evaluation/ml/v2/package_digest.json, which is committed.
"""
import argparse
import hashlib
import json
import shutil
import subprocess
from importlib.metadata import version
from pathlib import Path

from database import paths
from models import candidate_run
from models.candidates import CONFIG
from pipelines.gold.package_candidate import sha

ROOT = Path(__file__).resolve().parents[3]
ANCHOR = candidate_run.REPORTS / "package_digest.json"
IDS = ("risk_model_id", "forecast_model_id", "demand_model_id", "opportunity_bundle_id", "applicability_id")


def verify(pkg: Path) -> list[str]:
    """Problems found; empty means intact and equal to the committed anchor."""
    problems = []
    sums = dict(reversed(line.split("  ", 1)) for line in (pkg / "SHA256SUMS").read_text().splitlines())
    files = {str(p.relative_to(pkg)) for p in pkg.rglob("*") if p.is_file() and p != pkg / "SHA256SUMS"}
    problems += [f"unlisted: {f}" for f in sorted(files - set(sums))] + [f"missing: {f}" for f in sorted(set(sums) - files)]
    problems += [f"changed: {f}" for f in sorted(files & set(sums)) if sha(pkg / f) != sums[f]]
    anchor = json.loads(ANCHOR.read_text())
    if hashlib.sha256((pkg / "SHA256SUMS").read_bytes()).hexdigest() != anchor["sha256sums_sha256"]:
        problems.append("SHA256SUMS does not match the committed digest")
    return problems


def build() -> Path:
    dirty = subprocess.run(["git", "status", "--porcelain", "--", "src/models", "src/services", "src/pipelines", "config"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    if dirty:
        raise SystemExit("commit the code first; the package records the commit that produced it")
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    preview = candidate_run.preview_root()
    active = json.loads((preview / "gold" / "active.json").read_text())
    build_id = active["data_build_id"]
    if build_id != CONFIG["primary"]["build_id"]:
        raise SystemExit("preview points at a different data build")
    staging = paths.data_root() / "model_candidates" / "packages" / "_staging"
    shutil.rmtree(staging, ignore_errors=True)
    for k in IDS:
        src = preview / "models" / active[k]
        cards = [json.loads(p.read_text()) for p in src.glob("*card*.json")]
        if any(c.get("data_build_id", build_id) != build_id for c in cards):
            raise SystemExit(f"{active[k]} was trained on another build")
        shutil.copytree(src, staging / "models" / active[k])
    shutil.copytree(preview / "study", staging / "study")
    shutil.copytree(candidate_run.REPORTS, staging / "evidence", ignore=shutil.ignore_patterns(ANCHOR.name))
    shutil.copytree(ROOT / "docs" / "ml" / "model_cards", staging / "docs" / "model_cards")
    for f in ("ml/ML_EVALUATION_REPORT.md", "ml/MODEL_SELECTION_REPORT.md", "data/FEATURE_DICTIONARY.md", "ml/ML_METHODOLOGY.md", "ml/FEATURES.md"):
        shutil.copy2(ROOT / "docs" / f, staging / "docs" / Path(f).name)
    shutil.copy2(ROOT / "config" / "models.json", staging / "config.json")
    shutil.copy2(preview / "gold" / "active.json", staging / "preview_pointer.json")
    shutil.copy2(paths.data_root() / "reports" / "ml_evaluation_v2.html", staging / "ml_evaluation_v2.html")
    (staging / "PACKAGE_MANIFEST.json").write_text(json.dumps({
        "data_build_id": build_id, "schema_version": "data-contract-v2", "source_kind": "synthetic", "code_commit": commit,
        "status": "candidate: not published, not activated, not independently verified", "ml_readiness_gate": "NOT APPROVED",
        "model_ids": {k: active[k] for k in IDS}, "libraries": {p: version(p) for p in ("scikit-learn", "xgboost", "shap", "numpy", "pandas", "scipy", "duckdb")},
        "reproduce": ["python -m models.candidate_run", "python -m models.study.classify", "python -m models.study.forecast",
                      "python -m models.study.ops_study --scenarios <dir with seed scenario manifests>", "python -m models.applicability_build", "python -m models.opportunity_run",
                      "python -m models.evaluate_candidates", "python -m models.evaluate_opportunities", "python -m models.study.drift", "python -m models.study.documents",
                      "python -m models.study.report", "python -m models.study.package"]}, indent=2))
    files = sorted(p for p in staging.rglob("*") if p.is_file())
    (staging / "SHA256SUMS").write_text("".join(f"{sha(p)}  {p.relative_to(staging)}\n" for p in files))
    digest = hashlib.sha256((staging / "SHA256SUMS").read_bytes()).hexdigest()
    out = staging.parent / f"s42-v2-{digest[:12]}"
    staging.rename(out)
    ANCHOR.write_text(json.dumps({"package": out.name, "sha256sums_sha256": digest, "data_build_id": build_id, "code_commit": commit}, indent=2) + "\n")
    print(out, f"{len(files)} files, {sum(p.stat().st_size for p in out.rglob('*') if p.is_file()) / 1e6:.0f} MB, digest {digest}")
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify", type=Path)
    a = ap.parse_args()
    if a.verify:
        found = verify(a.verify)
        print(found or "package intact and matches the committed digest")
        raise SystemExit(1 if found else 0)
    build()
