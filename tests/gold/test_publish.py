"""Publishing a validated synthetic build as an immutable DuckDB snapshot (C1, C2)."""
import json
import os
import stat

import duckdb
import pyarrow.parquet as pq
import pytest

from database import paths
from pipelines.gold import publish
from tests.synthetic.test_generator import tiny_cfg
from pipelines.synthetic import generate


@pytest.fixture(scope="module")
def bronze(tmp_path_factory):
    root = tmp_path_factory.mktemp("bronze")
    generate.write(tiny_cfg(), root)
    return root / "test_tiny"


def test_data_root_reads_environment_and_defaults_to_checkout_data(monkeypatch, tmp_path):
    monkeypatch.setenv("AGRIINTEL_DATA_ROOT", str(tmp_path))
    assert paths.data_root() == tmp_path
    monkeypatch.delenv("AGRIINTEL_DATA_ROOT")
    assert paths.data_root().name == "data"


def test_publish_creates_immutable_snapshot_and_pointer(bronze, tmp_path):
    r = publish.publish(bronze, tmp_path)
    m = json.loads((bronze / "manifest.json").read_text())
    build = m["build_id"]
    gold = tmp_path / "gold"
    assert r["data_build_id"] == build
    assert json.loads((gold / "active.json").read_text()).keys() == {
        "data_build_id", "as_of_date", "risk_model_id", "forecast_model_id", "index_id", "published_at"}
    active = json.loads((gold / "active.json").read_text())
    assert active["data_build_id"] == build and active["as_of_date"] == "2026-10-31"
    assert active["risk_model_id"] is None and active["forecast_model_id"] is None and active["index_id"] is None
    for f in ("warehouse.duckdb", "manifest.json"):
        mode = (gold / build / f).stat().st_mode
        assert not mode & (stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH), f
    assert not [p for p in gold.iterdir() if p.name.startswith(".")]  # no staging leftovers


def test_row_counts_match_parquet_and_flag_marks_only_historical_receipts(bronze, tmp_path):
    publish.publish(bronze, tmp_path)
    build = json.loads((bronze / "manifest.json").read_text())["build_id"]
    con = duckdb.connect(str(tmp_path / "gold" / build / "warehouse.duckdb"), read_only=True)
    for p in sorted(bronze.glob("*.parquet")):
        assert con.execute(f'SELECT count(*) FROM "{p.stem}"').fetchone()[0] == pq.read_metadata(p).num_rows, p.stem
    flagged, opening, wrongly = con.execute("""
        SELECT count(*) FILTER (WHERE s.is_historical_receipt),
               (SELECT count(*) FROM equipment_unit WHERE origin = 'opening_stock'),
               count(*) FILTER (WHERE s.is_historical_receipt <> (s.received_on < DATE '2022-01-01'))
        FROM wholesale_shipment s""").fetchone()
    assert flagged == opening > 0 and wrongly == 0
    with pytest.raises(duckdb.Error):
        con.execute("DELETE FROM dealer")
    con.close()


def test_a_published_build_is_never_overwritten(bronze, tmp_path):
    publish.publish(bronze, tmp_path)
    before = (tmp_path / "gold" / "active.json").read_text()
    with pytest.raises(publish.PublishError, match="already published"):
        publish.publish(bronze, tmp_path)
    assert (tmp_path / "gold" / "active.json").read_text() == before


def test_failed_validation_publishes_nothing(bronze, tmp_path):
    bad = tmp_path / "bad_build"
    bad.mkdir()
    for p in bronze.iterdir():
        (bad / p.name).write_bytes(p.read_bytes())
    os.remove(bad / "retail_sale.parquet")                      # a required table disappears
    with pytest.raises(publish.PublishError, match="validation"):
        publish.publish(bad, tmp_path / "root")
    assert not (tmp_path / "root" / "gold" / "active.json").exists()
    assert not list((tmp_path / "root" / "gold").glob("*")) if (tmp_path / "root" / "gold").exists() else True


def test_active_pointer_keeps_model_ids_only_for_the_same_build(bronze, tmp_path):
    publish.publish(bronze, tmp_path)
    p = tmp_path / "gold" / "active.json"
    a = json.loads(p.read_text())
    a["risk_model_id"] = "risk-x"
    p.write_text(json.dumps(a))
    assert publish.merge_pointer(p, a["data_build_id"], "2026-10-31")["risk_model_id"] == "risk-x"
    assert publish.merge_pointer(p, "another-build", "2026-10-31")["risk_model_id"] is None


def test_build_info_dates_are_typed_dates(bronze, tmp_path):
    publish.publish(bronze, tmp_path)
    build = json.loads((bronze / "manifest.json").read_text())["build_id"]
    con = duckdb.connect(str(tmp_path / "gold" / build / "warehouse.duckdb"), read_only=True)
    types = dict(con.execute("SELECT column_name, data_type FROM duckdb_columns() WHERE table_name = 'build_info'").fetchall())
    con.close()
    assert types["as_of_date"] == "DATE" and types["history_start"] == "DATE" and types["forecast_horizon_months"] == "INTEGER"
