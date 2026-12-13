"""End-to-end: fixture written to Parquet (decimal/date32 types), validated via the CLI."""
import json

from conftest import make_tables
from validation.run import main


def write(tmp_path, tables, manifest=None):
    for name, df in tables.items():
        df.to_parquet(tmp_path / f"{name}.parquet", index=False)
    if manifest is not None:
        (tmp_path / "manifest.json").write_text(json.dumps(manifest))


def test_cli_passes_on_valid_parquet(tmp_path):
    write(tmp_path, make_tables(), {"build_id": "fixture", "inventory_age_basis": "dealer"})
    report = tmp_path / "out" / "report.json"
    assert main(["--data-dir", str(tmp_path), "--report", str(report)]) == 0
    rep = json.loads(report.read_text())
    assert rep["passed"] and rep["summary"]["fail"] == 0 and rep["row_counts"]["inventory_snapshot"] == 23


def test_cli_fails_closed_on_corrupt_parquet(tmp_path):
    t = make_tables()
    t["inventory_snapshot"] = t["inventory_snapshot"].iloc[1:]
    write(tmp_path, t)
    report = tmp_path / "report.json"
    assert main(["--data-dir", str(tmp_path), "--report", str(report)]) == 1
    failed = {r["check"] for r in json.loads(report.read_text())["results"] if r["status"] == "fail"}
    assert "inventory.snapshot_grid_coverage" in failed  # the only 2022-01-02 row was removed


def test_cli_fails_when_required_table_missing(tmp_path):
    t = make_tables()
    del t["retail_sale"]
    write(tmp_path, t)
    assert main(["--data-dir", str(tmp_path)]) == 1
