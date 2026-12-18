"""Supplement check_ml_reuse.py on isolated copies. Run from the implementation checkout with PYTHONPATH=src."""
import json
import os
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from contracts.models import Scope
from pipelines.gold.marts import build
from services.metrics import ModelUnavailable
from services.opportunities import simulate_scenario


def reject(fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except (ValueError, ModelUnavailable):
        return
    raise AssertionError(f"{fn.__name__} returned a result for invalid input")


def check(root, package, warehouse):
    active = json.loads((package / "preview_pointer.json").read_text())
    gold = root / "gold" / active["data_build_id"]
    gold.mkdir(parents=True)
    (gold / "warehouse.duckdb").symlink_to(warehouse.resolve(strict=True))
    for name in ("models", "marts"):
        shutil.copytree(package / name, root / name)
    pointer = root / "gold/active.json"
    pointer.write_text(json.dumps(active))
    mart = build(root)
    assert mart.name == json.loads((package / "PACKAGE_MANIFEST.json").read_text())["mart"]
    mart.chmod(0o755)
    for name in ("manifest.json", "marts.duckdb"):
        file = mart / name
        clean = file.read_bytes()
        file.unlink()
        reject(build, root)
        file.write_bytes(clean)
        assert build(root) == mart
    for key in ("data_build_id", "as_of_date", "risk_model_id", "forecast_model_id", "demand_model_id",
                "opportunity_bundle_id", "applicability_id", "policy_sha256"):
        pointer.write_text(json.dumps(active | {key: "other"}))
        reject(build, root)
    pointer.write_text(json.dumps(active))
    assert build(root) == mart
    scope = Scope(as_of_date=active["as_of_date"])
    for key, limit in (("price_change_pct", 15), ("rate_change_points", 3)):
        for value in (float("nan"), float("inf"), -float("inf"), True, None, "0", [], 1j, limit+.01, -limit-.01):
            reject(simulate_scenario, scope, root=root, **{key: value})
    for price, rate in ((0, 0), (1.25, -.5), (-15, -3), (15, 3)):
        result = simulate_scenario(scope, price, rate, root=root)
        assert not result.error and result.rows and result.evidence
        assert all(e.source_kind == "assumption" for e in result.evidence)
        assert all(row["scenario_revenue_usd"] > 0 for row in result.rows)
    print("Passed missing files, eight identities, valid reuse, 20 invalid scenarios and four valid controls")


if __name__ == "__main__":
    with TemporaryDirectory() as temp:
        check(Path(temp), Path(os.environ["P"]), Path(os.environ["W"]))
