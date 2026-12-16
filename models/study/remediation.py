"""Assemble a quarantined S42 preview. Run only on the anchored input."""

import hashlib
import json
import shutil
import sys
from pathlib import Path

import pandas as pd

from models.study import package, replay
from pipelines.gold import marts
from pipelines.gold.package_candidate import sha
from services.integrity import BUILD, KEYS, PIN


def write(path, obj):
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n")


def seal(folder):
    files = {f.name: sha(f) for f in sorted(folder.iterdir()) if f.is_file() and f.name != "SHA256SUMS"}
    (folder / "SHA256SUMS").write_text("".join(f"{v}  {k}\n" for k, v in files.items()))
    return sha(folder / "SHA256SUMS")


def prepare(src, preview, work, dest):
    if package.verify(src):
        raise ValueError("untrusted source package")
    dest.mkdir()
    a = json.loads((src / "preview_pointer.json").read_text())
    warehouse = preview / "gold" / BUILD / "warehouse.duckdb"
    gold = dest / "gold" / BUILD
    gold.mkdir(parents=True)
    (gold / "warehouse.duckdb").symlink_to(warehouse.resolve())
    replay.forecasts(src, work)
    evidence = dest / "evidence"
    evidence.mkdir()
    for name in ["risk.html", "forecast.json"]:
        shutil.copy(work / name, evidence / name)
    checks = json.loads((work / "checks.json").read_text())
    shutil.copytree(src / "models", dest / "models")
    models = dest / "models"
    for item in models.rglob("*"):
        item.chmod(0o755 if item.is_dir() else 0o644)
    old = models / a["opportunity_bundle_id"]
    new = old.with_name(old.name.rsplit("-", 1)[0] + "-" + sha(work / "models.joblib")[:12] + "-review")
    old.rename(new)
    a["opportunity_bundle_id"] = new.name
    shutil.copy(work / "models.joblib", new / "models.joblib")
    checks["digests"].pop(old.name)
    checks["digests"][new.name] = sha(new / "models.joblib")
    write(evidence / "checks.json", checks)
    rep = new / "scores_replacement.parquet"
    r = pd.read_parquet(rep)
    merged = r.merge(pd.read_parquet(work / "open.parquet"), on=["customer_id", "product_family"], validate="1:1")
    assert len(merged) == len(r)
    merged.to_parquet(rep, index=False)
    growth = new / "growth.parquet"
    g = pd.read_parquet(growth).query("kind=='aftermarket'")
    g.to_parquet(growth, index=False)
    card = json.loads((new / "card.json").read_text())
    card["model_id"] = new.name
    card["report"]["growth"].update(rows=len(g), by_kind={"aftermarket": len(g)})
    card["report"]["growth"]["probability_gates"].pop("replacement", None)
    card["limitations"] = [
        "Replacement review only",
        "Parts only, service unsupported",
        "Monitor anomalies only",
        "Withhold flagged win-back likelihood",
    ]
    write(new / "card.json", card)
    seal(new)
    old = models / a["applicability_id"]
    policy = json.loads((old / "card.json").read_text())
    dependencies = {k: a[k] for k in KEYS[:-1]}
    schemas = {k: json.loads((models / v / "card.json").read_text())["features"] for k, v in dependencies.items()}
    policy.update(
        compatible_data_build_ids=[BUILD],
        models=dependencies,
        schema_sha256=hashlib.sha256(json.dumps(schemas, sort_keys=True).encode()).hexdigest(),
        required_sha256={v: sha(models / v / "SHA256SUMS") for v in dependencies.values()},
        references_sha256=sha(old / "references.json"),
    )
    pid = (
        "applicability-envelope-3a0ed2a85d-"
        + hashlib.sha256(json.dumps(policy, sort_keys=True).encode()).hexdigest()[:12]
    )
    old.rename(models / pid)
    policy["model_id"] = a["applicability_id"] = pid
    write(models / pid / "card.json", policy)
    a["policy_sha256"] = seal(models / pid)
    write(dest / "gold/active.json", a)
    files = {str(f.relative_to(dest)): sha(f) for f in models.glob("*/*") if f.is_file()}
    files[f"gold/{BUILD}/warehouse.duckdb"] = sha(warehouse)
    write(PIN, {k: a[k] for k in (*KEYS, "policy_sha256")} | {"files": files})
    print(marts.build(dest))


if __name__ == "__main__":
    prepare(*map(Path, sys.argv[1:]))
