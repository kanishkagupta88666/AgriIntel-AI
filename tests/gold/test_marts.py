"""Marts reconcile with SQL written independently against the warehouse (dev-scale build)."""
import json
from datetime import date

import duckdb
import pytest

from contracts.models import Scope
from pipelines.gold import marts
from services import commercial


@pytest.fixture(scope="module")
def built(dev_models_root):
    root, _ = dev_models_root
    out = marts.build(root)
    m = duckdb.connect(str(out / "marts.duckdb"), read_only=True)
    a = json.loads((root / "gold" / "active.json").read_text())
    w = duckdb.connect(str(root / "gold" / a["data_build_id"] / "warehouse.duckdb"), read_only=True)
    one = lambda con, q: con.execute(q).fetchone()[0]  # noqa: E731
    return root, out, lambda q: one(m, q), lambda q: one(w, q)


def test_marts_reconcile_with_the_warehouse(built):
    _, _, m, w = built
    for mart, col in (("mart_dealer_month", "retail_usd"), ("mart_demand_history", "retail_usd")):
        assert m(f"SELECT sum({col}) FROM {mart}") == w("SELECT sum(retail_usd) FROM retail_sale")
    assert m("SELECT sum(retail_units) FROM mart_dealer_month") == w("SELECT count(*) FROM retail_sale")
    assert m("SELECT sum(units) FROM mart_inventory_health") == w("SELECT count(*) FROM inventory_snapshot")
    assert m("SELECT sum(offers) FROM mart_financing") == w("SELECT count(*) FROM financing_offer")
    assert m("SELECT count(*) FROM mart_equipment_lifecycle") == w(
        "SELECT count(*) FROM fleet_ownership WHERE start_date <= DATE '2026-10-31' AND (end_date IS NULL OR end_date > DATE '2026-10-31')")
    assert m("SELECT count(*) FROM mart_crm_pipeline WHERE is_open") == w(
        "SELECT count(*) FROM crm_opportunity o WHERE created_on <= DATE '2026-10-31' AND NOT EXISTS (SELECT 1 FROM crm_stage_event e "
        "WHERE e.opportunity_id = o.opportunity_id AND e.stage IN ('won','lost') AND e.event_date <= DATE '2026-10-31')")


def test_crm_service_matches_the_mart(built):
    root, _, m, _ = built
    rows = commercial.get_crm_stage_metrics(Scope(as_of_date=date(2026, 10, 31)), root=root).rows
    assert sum(r["value"] for r in rows if r["metric"] == "open_opportunities") == m("SELECT count(*) FROM mart_crm_pipeline WHERE is_open")


def test_compare_dealers_matches_the_dealer_month_mart(built):
    root, _, m, _ = built
    rows = commercial.compare_dealers(Scope(as_of_date=date(2026, 10, 31)), root=root).rows
    want = m("SELECT sum(retail_usd) FROM mart_dealer_month WHERE month BETWEEN DATE '2025-11-01' AND DATE '2026-10-31'")
    assert sum(r["retail_usd"] for r in rows) == pytest.approx(float(want))


def test_marts_are_versioned_and_not_rebuilt_in_place(built):
    root, out, _, _ = built
    assert marts.build(root) == out and json.loads((out / "manifest.json").read_text())["mart_id"] == out.name


def test_mart_reuse_checks_files_and_dependencies(built, tmp_path, monkeypatch):
    import shutil

    root, original, *_ = built
    folder = shutil.copytree(original, tmp_path / original.name)
    active = json.loads((root / "gold/active.json").read_text())
    ids = json.loads((folder / "manifest.json").read_text())["model_ids"]
    trusted = marts._local[original.absolute()]
    with pytest.raises(ValueError, match="trusted"):
        marts._reuse(folder, active, ids)
    monkeypatch.setitem(marts._local, folder.absolute(), trusted)
    assert marts._reuse(folder, active, ids) == folder
    for key in ("risk_model_id", "applicability_id", "policy_sha256"):
        with pytest.raises(ValueError, match="incompatible"):
            marts._reuse(folder, active, ids | {key: "changed"})
    for key in ("data_build_id", "as_of_date"):
        with pytest.raises(ValueError, match="incompatible"):
            marts._reuse(folder, active | {key: "other"}, ids)
    for name in ("manifest.json", "marts.duckdb"):
        file = folder / name
        file.unlink()
        with pytest.raises(ValueError, match="missing"):
            marts._reuse(folder, active, ids)
        file.write_bytes(b"{}")
        with pytest.raises(ValueError, match="checksum"):
            marts._reuse(folder, active, ids)
        shutil.copyfile(original / name, file)
    monkeypatch.setitem(marts._local, folder.absolute(), (*trusted[:2], "different schema"))
    with pytest.raises(ValueError, match="schema"):
        marts._reuse(folder, active, ids)
