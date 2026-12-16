# pipelines/report: interactive data profile

Builds one self-contained HTML file (plotly inline, 17 MB, works offline) from the Parquet of a candidate build, two more seeds, and the published DuckDB snapshot. Read-only: nothing is regenerated, trained or published.

    python -m pipelines.report.build_report --candidate-dir <bronze>/interview --seed-dir <b7>/interview --seed-dir <b2026>/interview \
        --published-root $AGRIINTEL_DATA_ROOT --out $AGRIINTEL_DATA_ROOT/reports/agriintel_data_profile_v1a4.html

Files: `analyze.py` (every number, from the tables), `descriptions.py` (hand-written table and column meanings), `build_report.py` (layout, charts, diagrams). The HTML is not committed (generated, large). Verified by loading in a browser: 53 charts render, no console errors except a missing favicon.
