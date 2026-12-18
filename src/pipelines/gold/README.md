# pipelines/gold: snapshot publishing

**Purpose.** Turn a validated synthetic Bronze build into the immutable DuckDB snapshot that the metric service, the MCP server and the dashboard read ([C1 and C2](../../../docs/architecture/INTERFACE_CONTRACTS.md)). All rows are synthetic.

| File | Responsibility |
|---|---|
| `publish.py` | Validate, load, flag, reconcile, make read-only, move into place, swap `active.json` |
| `../../database/paths.py` | `data_root()` (`AGRIINTEL_DATA_ROOT`, else `./data`), `read_active()` |

**Input.** A Bronze build folder (19 Parquet files plus `manifest.json`), e.g. `data/bronze/synthetic/dev`.

**Output** under `$AGRIINTEL_DATA_ROOT/gold/`:
- `<data_build_id>/warehouse.duckdb`: one table per Parquet file with the same name and columns, plus `wholesale_shipment.is_historical_receipt` and a one-row `build_info`. Dimensions: `territory`, `dealer`, `dealer_brand`, `customer`, `product`. Facts: shipments, retail sales, movements, snapshots, opportunities, stage events, service, parts, upgrades, targets. No copies or renamed tables.
- `<data_build_id>/manifest.json`: the Bronze manifest plus a `gold` block (row counts, bytes, build seconds, peak memory, DuckDB version).
- `active.json`: `data_build_id`, `as_of_date`, `risk_model_id`, `forecast_model_id`, `index_id`, `published_at`. Model and index IDs are kept only when the pointer already names the same data build, otherwise they are null.

**Rules enforced.** `validation.run` must exit 0 with default limits (run as a subprocess; this package never imports it). The row count of every table must equal its Parquet file and the manifest. Files are made read-only. An existing build ID is never overwritten. A failure removes the staging folder and leaves `active.json` untouched.

**Physical layout.** One DuckDB file per build, no partitioning: the largest table has 76,114 rows. DuckDB's own row groups give pruning. Reconsider if interview-scale queries measure slow.

**Run and verify**
```bash
PYTHONPATH=src .venv/bin/python -m pipelines.gold.publish --bronze data/bronze/synthetic/dev   # honours AGRIINTEL_DATA_ROOT
.venv/bin/python -m pytest tests/gold -q                                      # 6 tests, tiny build in a temp folder
```
Consumers open the file with `duckdb.connect(path, read_only=True)` and use `con.execute(sql).fetchone()`. In DuckDB 2.0 relations from `con.sql()` have no `fetchone()`.
