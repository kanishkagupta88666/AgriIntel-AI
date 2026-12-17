"""Negative gate probes. Run with the implementation checkout on PYTHONPATH, P and W set.
Only temporary copies are mutated. A successful command means all invalid inputs failed closed.
"""
import json
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from contracts.models import Scope
from pipelines.gold.marts import build
from services import opportunities
from services.metrics import ModelUnavailable


def check(package, warehouse, root):
    active = json.loads((package / "preview_pointer.json").read_text())
    for folder in ("models", "marts"):
        shutil.copytree(package / folder, root / folder)
    gold = root / "gold" / active["data_build_id"]
    gold.mkdir(parents=True)
    (gold / "warehouse.duckdb").symlink_to(warehouse.resolve(strict=True))
    (gold.parent / "active.json").write_text(json.dumps(active))
    scope = Scope(as_of_date=active["as_of_date"])
    failures = []
    if not opportunities.simulate_scenario(scope, root=root).rows:
        raise RuntimeError("valid control failed")
    for field in ("price_change_pct", "rate_change_points"):
        try:
            result = opportunities.simulate_scenario(scope, root=root, **{field: float("nan")})
        except ValueError:
            continue
        if not result.error or result.rows or result.evidence:
            failures.append(field)

    mart = build(root)
    mart.chmod(0o755)
    for name in ("manifest.json", "marts.duckdb"):
        path = mart / name
        clean = path.read_bytes()
        path.chmod(0o644)
        path.write_text('{"data_build_id":"other","model_ids":{}}')
        try:
            returned = build(root)
            if (returned / name).read_bytes() != clean:
                failures.append(name)
        except (ModelUnavailable, ValueError):
            pass
        finally:
            path.write_bytes(clean)
    return failures


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        failures = check(Path(os.environ["P"]), Path(os.environ["W"]), Path(folder))
        if failures:
            raise SystemExit("Accepted incompatible inputs: " + ", ".join(failures))
