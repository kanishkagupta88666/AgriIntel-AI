"""Versioned Gold marts over one warehouse: a separate DuckDB file beside it; the warehouse is read only. SYNTHETIC data.

    python -m pipelines.gold.marts --root ROOT        (ROOT holds gold/active.json and models/)

Writes ROOT/marts/<mart_id>/marts.duckdb + manifest.json. mart_id covers the build, the model ids and this file's SQL.
"""
import argparse
import hashlib
import json
import os
import shutil
from pathlib import Path

import duckdb

from database import paths
from pipelines.gold.package_candidate import sha
from services.integrity import verify

# every mart is history up to the build's as_of date; forecasts and scores are only in the two model marts
SQL = {
    "mart_dealer_month": """
        WITH s AS (SELECT dealer_id, date_trunc('month', sale_date) m, count(*) units, sum(retail_usd) retail_usd, sum(discount_usd) discount_usd
                   FROM w.retail_sale WHERE sale_date <= $a GROUP BY 1, 2),
             t AS (SELECT dealer_id, CAST(month AS TIMESTAMP) m, sum(target_retail_usd) target_usd, sum(target_retail_units) target_units
                   FROM w.sales_target WHERE month <= $a AND planned_on <= $a GROUP BY 1, 2)
        SELECT dealer_id, CAST(coalesce(s.m, t.m) AS DATE) AS month, d.territory_id, d.size_band, coalesce(units, 0) retail_units, coalesce(retail_usd, 0) retail_usd,
               coalesce(discount_usd, 0) discount_usd, target_usd, target_units, CASE WHEN target_usd > 0 THEN coalesce(retail_usd, 0) / target_usd END attainment
        FROM s FULL OUTER JOIN t USING (dealer_id, m) JOIN w.dealer d USING (dealer_id) ORDER BY 1, 2""",
    "mart_demand_history": """
        SELECT CAST(date_trunc('month', r.sale_date) AS DATE) AS month, d.territory_id, p.product_family, count(*) retail_units, sum(r.retail_usd) retail_usd
        FROM w.retail_sale r JOIN w.equipment_unit e USING (unit_id) JOIN w.product p USING (product_id) JOIN w.dealer d ON d.dealer_id = r.dealer_id
        WHERE r.sale_date <= $a GROUP BY 1, 2, 3 ORDER BY 1, 2, 3""",
    "mart_inventory_health": """
        SELECT i.snapshot_date, i.dealer_id, p.product_family, count(*) units, count(*) FILTER (WHERE i.days_in_stock > 180) units_over_180d,
               count(*) FILTER (WHERE i.floorplan_expiry_on <= i.snapshot_date + 30) floorplan_due_30d, median(i.days_in_stock) median_days_in_stock
        FROM w.inventory_snapshot i JOIN w.product p USING (product_id) WHERE i.snapshot_date <= $a GROUP BY 1, 2, 3 ORDER BY 1, 2, 3""",
    "mart_equipment_lifecycle": """
        WITH h AS (SELECT unit_id, max(engine_hours) engine_hours, max(service_date) last_service_on, count(*) service_visits
                   FROM w.service_record WHERE service_date <= $a GROUP BY 1)
        SELECT o.customer_id, e.unit_id, CASE WHEN p.launched_on <= $a THEN p.product_id END product_id,
               CASE WHEN p.launched_on <= $a THEN p.product_family END product_family, e.manufactured_on, o.start_date AS owned_since,
               date_diff('day', e.manufactured_on, $a) / 365.25 age_years, h.engine_hours, h.last_service_on, coalesce(h.service_visits, 0) service_visits
        FROM w.fleet_ownership o JOIN w.equipment_unit e USING (unit_id) JOIN w.product p USING (product_id) LEFT JOIN h USING (unit_id)
        WHERE o.start_date <= $a AND (o.end_date IS NULL OR o.end_date > $a) ORDER BY 1, 2""",
    "mart_crm_pipeline": """
        WITH last AS (SELECT opportunity_id, arg_max(stage, sequence) stage, max(event_date) stage_on FROM w.crm_stage_event WHERE event_date <= $a GROUP BY 1)
        SELECT o.opportunity_id, o.dealer_id, o.customer_id, CASE WHEN p.launched_on <= $a THEN p.product_family END quoted_product_family,
               o.created_on, l.stage, l.stage_on, l.stage NOT IN ('won', 'lost') AS is_open, o.quoted_value_usd
        FROM w.crm_opportunity o JOIN last l USING (opportunity_id) JOIN w.product p ON p.product_id = o.quoted_product_id
        WHERE o.created_on <= $a ORDER BY 1""",
    "mart_financing": """
        SELECT CAST(date_trunc('month', f.effective_on) AS DATE) AS month, f.dealer_id, count(*) offers, avg(f.annual_rate_pct) mean_offer_rate_pct,
               avg(f.term_months) mean_term_months, avg(f.down_payment_usd) mean_down_payment_usd
        FROM w.financing_offer f WHERE f.effective_on <= $a GROUP BY 1, 2 ORDER BY 1, 2""",
}


# From the independently checked s42-v2-a3ef88e10f7e inventory. Never trust
# checksums supplied by the directory whose contents we are about to reuse.
_SEALED = {
    "marts-3a0ed2a85d-3dbd6594": (
        "3ece5b7590e40ebc1625009294773ad81ab03118fc4b79eaa5f84ecb599420bf",
        "a3973e053ba357b57840b3c0f8d5c9d46b7551b02141890d4c2179123186f2ff",
        "9c50179bbff2c70676b166a3efac3abc0af96aa17d591047d28e29ba894347fb",
    )
}
# Scratch builds have no release authority. Only their creator can vouch for them.
_local: dict[Path, tuple[str, str, str]] = {}


def _schema(con):
    columns = con.execute("""SELECT table_name, column_name, data_type FROM information_schema.columns
                             WHERE table_schema='main' ORDER BY table_name, ordinal_position""").fetchall()
    return hashlib.sha256(json.dumps(columns).encode()).hexdigest()


def _reuse(folder, active, ids):
    expected = _local.get(folder.absolute(), _SEALED.get(folder.name))
    if not expected:
        raise ValueError(f"No trusted checksums for {folder.name}. Build in a fresh isolated root.")
    manifest, database = folder / "manifest.json", folder / "marts.duckdb"
    try:
        if folder.is_symlink() or set(folder.iterdir()) != {manifest, database}:
            raise ValueError("missing or unexpected mart files")
        for file, digest in zip((manifest, database), expected[:2]):
            if file.is_symlink() or not file.is_file() or sha(file) != digest:
                raise ValueError(f"mart checksum mismatch for {file.name}")
        meta = json.loads(manifest.read_text())
        identity = {"mart_id": folder.name, "data_build_id": active["data_build_id"], "model_ids": ids,
                    "as_of": active["as_of_date"], "source_kind": "synthetic", "bytes": database.stat().st_size}
        if any(meta.get(k) != v for k, v in identity.items()):
            raise ValueError("incompatible mart manifest")
        with duckdb.connect(str(database), read_only=True) as con:
            tables = {n for n, in con.execute("SHOW TABLES").fetchall()}
            if _schema(con) != expected[2] or tables != set(meta["rows"]):
                raise ValueError("incompatible mart schema")
            if any(con.table(n).aggregate("count(*)").fetchall()[0][0] != count for n, count in meta["rows"].items()):
                raise ValueError("mart row count mismatch")
    except (OSError, duckdb.Error, KeyError) as exc:
        raise ValueError(f"Cannot verify mart {folder.name}") from exc
    return folder


def build(root: Path, customer_features=True) -> Path:
    active = paths.read_active(root)
    verify(active, root)
    db = paths.gold_dir(root) / active["data_build_id"] / "warehouse.duckdb"
    ids = {k: active.get(k) for k in ("risk_model_id", "forecast_model_id", "demand_model_id", "opportunity_bundle_id", "applicability_id", "policy_sha256")}
    mid = "marts-" + active["data_build_id"].rsplit("-", 1)[-1] + "-" + hashlib.sha256(json.dumps([SQL, ids, customer_features, "policy-adjusted-v1"], sort_keys=True).encode()).hexdigest()[:8]
    final = root / "marts" / mid
    with duckdb.connect(str(db), read_only=True) as warehouse:
        info = warehouse.execute("SELECT data_build_id, as_of_date FROM build_info").fetchall()
    if len(info) != 1 or info[0][0] != active["data_build_id"] or str(info[0][1]) != active.get("as_of_date"):
        raise ValueError("mart warehouse identity or origin mismatch")
    if final.exists() or final.is_symlink():
        return _reuse(final, active, ids)
    tmp = root / "marts" / f".staging-{mid}-{os.getpid()}"
    tmp.mkdir(parents=True)
    try:
        con = duckdb.connect(str(tmp / "marts.duckdb"))
        con.execute(f"ATTACH '{db}' AS w (READ_ONLY)")
        a = con.execute("SELECT as_of_date FROM w.build_info").fetchone()[0]
        for name, sql in SQL.items():
            con.execute(f"CREATE TABLE {name} AS " + sql.replace("$a", f"DATE '{a}'"))
        files = {}
        if ids["risk_model_id"]:
            files["mart_predictions_dealer_risk"] = root / "models" / ids["risk_model_id"] / "predictions.parquet"
        if ids["demand_model_id"]:
            files["mart_predictions_demand"] = root / "models" / ids["demand_model_id"] / "predictions.parquet"
        if ids["opportunity_bundle_id"]:
            files["mart_growth_opportunities"] = root / "models" / ids["opportunity_bundle_id"] / "growth.parquet"
        for name, f in files.items():
            if active.get("applicability_id") and name != "mart_growth_opportunities":
                from services.predictions import applicable
                from services.commercial import _demand_applicability
                import pandas as pd
                raw = pd.read_parquet(f)
                if name == "mart_predictions_dealer_risk":
                    adjusted = applicable(raw, active, root)
                    adjusted.loc[adjusted.risk_probability.isna(), "risk_margin"] = float("nan")
                else:
                    adjusted = _demand_applicability(raw, active, root)[0]
                con.register("adjusted_rows", adjusted)
                con.execute(f"CREATE TABLE {name} AS SELECT * FROM adjusted_rows")
                con.unregister("adjusted_rows")
            else:
                con.execute(f"CREATE TABLE {name} AS SELECT * FROM read_parquet('{f}')")
        if customer_features:
            from models import data
            from pipelines.features.customer import customer_frame, owned_units
            import pandas as pd
            t, _ = data.load_tables(root)
            cf = customer_frame(t, pd.Timestamp(a), owned_units(t, pd.Timestamp(a))).reset_index()
            con.register("cf", cf)
            con.execute(f"CREATE TABLE mart_customer_features AS SELECT DATE '{a}' AS as_of, * FROM cf")
            con.unregister("cf")
        counts = {n: con.execute(f"SELECT count(*) FROM {n}").fetchone()[0] for (n,) in con.execute("SHOW TABLES").fetchall()}
        con.close()
        (tmp / "manifest.json").write_text(json.dumps({"mart_id": mid, "data_build_id": active["data_build_id"], "as_of": str(a), "model_ids": ids,
                                                       "source_kind": "synthetic", "rows": counts, "bytes": (tmp / "marts.duckdb").stat().st_size}, indent=2))
        with duckdb.connect(str(tmp / "marts.duckdb"), read_only=True) as built:
            schema = _schema(built)
        seal = (sha(tmp / "manifest.json"), sha(tmp / "marts.duckdb"), schema)
        os.replace(tmp, final)
        _local[final.absolute()] = seal
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return final


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", type=Path, required=True)
    out = build(ap.parse_args(argv).root)
    print((out / "manifest.json").read_text())


if __name__ == "__main__":
    main()
