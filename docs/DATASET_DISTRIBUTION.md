# Private synthetic dataset distribution

Status: prepared, not active. No candidate 1a.4 archive may be uploaded or activated until independent approval.

## Release contents

Each approved release must be a private GitHub Release asset bundle containing:

- versioned DuckDB warehouse
- versioned Parquet bundle
- `manifest.json`
- `DATA_DICTIONARY.md`
- `schema-v2.json`
- validation and reconciliation reports
- generation configuration
- `SHA256SUMS`
- license/synthetic-data notice

Bulk files remain outside normal Git history.

## Manifest fields

Required: `data_build_id`, `schema_version`, `generator_commit`, `warehouse`, `parquet_bundle`, `validation_report`, `reconciliation_report`, `data_dictionary`, `generation_config`, `sha256`.

## Verification

Local and cloud environments use the same script:

```bash
python scripts/verify_dataset_release.py \
  --release-dir /path/to/private/release \
  --manifest manifest.json \
  --checksums SHA256SUMS
```

The script fails closed on missing manifest fields, missing files or checksum mismatch. GitHub Release authorization is an access-control concern; assets are private and synthetic.

## Download through GitHub

```bash
python scripts/download_dataset_release.py \
  --repo kanishkagupta88666/AgriIntel-AI \
  --tag DATASET_TAG \
  --destination /secure/local/dataset \
  --pattern "SHA256SUMS" \
  --pattern "*.json" \
  --pattern "*.parquet" \
  --pattern "*.duckdb"
```

The script requires `gh auth login` or an authorized `GH_TOKEN`. It downloads assets only and runs `verify_dataset_release.py`; it never creates a release or activates a snapshot.
