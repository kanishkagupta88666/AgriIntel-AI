"""Read an already rehearsed isolated preview with the approved data checkout's Python."""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

BUILD = "syn-interview-s42-v2.0-3a0ed2a85d"
PACKAGE = "s42-v2-a3ef88e10f7e"
INVENTORY = "a3ef88e10f7e4d128d5054c1cc70c9a00acc0a3015e8127c7646a292e57cafd1"
WAREHOUSE = "0f4da32705bb35c4add152f02862ed2e6a1e6b807c90da98bd5531b7480029c5"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def validate(root: Path, repo: Path):
    """Fail before importing services if the runtime, inventory or warehouse differs."""
    package = repo / "data/models" / PACKAGE
    if subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=repo, text=True
    ).strip() not in (
        "597295276d158af0c272758a677378f5c03f1566",
        "ac5770c0a0f00a60b6500ec0b8e4f6b945ce2cdc",
    ) or subprocess.check_output(
        [
            "git",
            "status",
            "--porcelain",
            "--",
            "services",
            "models",
            "contracts",
            "database",
            "pipelines",
        ],
        cwd=repo,
    ):
        raise ValueError("Use the clean reviewed Data runtime from the closure report.")
    sums = package / "SHA256SUMS"
    if (
        digest(sums) != INVENTORY
        or digest(root / "gold" / BUILD / "warehouse.duckdb") != WAREHOUSE
    ):
        raise ValueError("Unapproved warehouse or model inventory.")
    for line in sums.read_text().splitlines():
        sha, name = line.split("  ", 1)
        if digest(package / name) != sha:
            raise ValueError("Candidate changed.")
        if name.startswith(("models/", "marts/")) and digest(root / name) != sha:
            raise ValueError("Unrecognized isolated copy.")
    pointer = root / "gold/active.json"
    if pointer.is_symlink() or json.loads(pointer.read_text()) != json.loads(
        (package / "preview_pointer.json").read_text()
    ):
        raise ValueError("Use only the isolated candidate pointer.")


def read(repo, root, scope):
    result = subprocess.run(
        [repo / ".venv/bin/python", "-I", Path(__file__).resolve()],
        cwd=repo,
        env={**os.environ, "AGRIINTEL_DATA_ROOT": str(root)},
        input=scope.model_dump_json(),
        text=True,
        capture_output=True,
        check=True,
        timeout=90,
    )
    return json.loads(result.stdout)


def collect():
    # Import the reviewed runtime's own contracts and services before Product presentation helpers.
    sys.path[:0] = [str(Path.cwd()), str(Path(__file__).resolve().parents[1])]
    from contracts.models import Scope
    from services import commercial, metrics, opportunities, predictions
    from ui import data

    scope = Scope.model_validate_json(sys.stdin.read())
    point = scope.model_copy(update={"period_start": None, "period_end": None})
    feeds = {}

    def add(key, fn, *args):
        try:
            result = fn(*args)
            if result.data_build_id == BUILD and not result.error:
                feeds[key] = result.model_dump(mode="json")
        except (ValueError, RuntimeError, OSError, KeyError):
            pass  # Missing feed is surfaced explicitly by the UI.

    add("sales", metrics.get_sales_metrics, scope, "month")
    add("kpis", data.kpis, scope)
    add("dealers", data.dealers, scope)
    add("inventory", data.inventory, point)
    add("risks", predictions.rank_risks, point, 120)
    add("priorities", commercial.rank_priorities, point, 120)
    add("crm", commercial.get_crm_stage_metrics, point)
    add("demand", commercial.forecast_demand, point)
    add("growth", opportunities.list_growth_opportunities, point)
    for kind in ("ptx", "replacement", "conversion"):
        add(kind, opportunities.list_scores, point, kind)
    add("inactive", opportunities.list_inactive_customers, point)
    add("market", opportunities.get_market_summary, point)
    if point.dealer_id and not point.product_family:
        add("forecast", predictions.predict_dealer_risk, point)
        for row in feeds.get("forecast", {}).get("rows", []):
            if row["dealer_id"] == point.dealer_id:
                add("drivers", predictions.explain_prediction, row["prediction_id"])
                break
    # Never label unsupported growth kinds as approved opportunities.
    if any(
        row["kind"] != "aftermarket" for row in feeds.get("growth", {}).get("rows", [])
    ):
        feeds.pop("growth")
    print(json.dumps(feeds, allow_nan=False))


if __name__ == "__main__":
    collect()
