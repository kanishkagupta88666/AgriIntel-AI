# pipelines/report: interactive data profile

Builds one self-contained HTML file (plotly inline, 17 MB, works offline) from the Parquet of a candidate build, two more seeds, and the published DuckDB snapshot. Read-only: nothing is regenerated, trained or published.

    PYTHONPATH=src python -m pipelines.report.build_report --candidate-dir <bronze>/interview --seed-dir <b7>/interview --seed-dir <b2026>/interview \
        --published-root $AGRIINTEL_DATA_ROOT --scenarios artifacts/evaluation/scenarios/scenarios_v2.json --out $AGRIINTEL_DATA_ROOT/reports/agriintel_data_profile_v2.html

Files: `analyze.py` (every number, from the tables), `descriptions.py` (hand-written table and column meanings), `build_report.py` (layout, charts, diagrams), `sections_v2.py` (financing and profitability, allocation and fulfilment, engagement and close estimates, launches, scenarios; shown only when the candidate has the schema v2 tables). The HTML is not committed (generated, large). Static check of the v2 report: 20+ sections, every chart is a Plotly figure with its data inline; a browser load was not repeated for v2 because serving the file over local HTTP was not permitted in this session (file: URLs cannot be loaded by the automation browser). Open it with `open <path>`.