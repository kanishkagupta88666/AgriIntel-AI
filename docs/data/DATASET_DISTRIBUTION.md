# Private synthetic dataset distribution

> **Historical record.** No GitHub Release was published. The approved packages remain on the original Mac. **The repository is now public, so Release assets would be public too. Do not upload private packages as described below.** Current state: [final handover](../handover/FINAL_PROJECT_HANDOVER.md).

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

## Artifact integrity format

Each revised package and model artifact folder has:

- `SHA256SUMS`: SHA-256 for every artifact file except the checksum file itself.
- `PACKAGE_MANIFEST.json` or `card.json`: build/model compatibility metadata.
- `INTEGRITY_MANIFEST.json` for dataset packages: build ID, schema version, generation/model compatibility and the list of protected artifact files.
- Outer release tarball checksum: the independent release-level anchor. It prevents an archive and embedded integrity metadata from being silently replaced together.

The verifier fails on missing files, checksum mismatch, build-ID mismatch, schema mismatch or model/dataset compatibility mismatch. Existing approved 1a.2/v2 packages remain preserved and their original checksums remain valid; revised packages are a new format, not an edit of originals.
