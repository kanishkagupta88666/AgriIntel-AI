# ui/ and the product layer (Agent 3)
Purpose: the three workspaces (Command Center, AI Copilot, Decision & Impact) over one published snapshot. **Status: shell and components verified on labelled fixtures; not yet connected to real data.**

| File | Role |
|---|---|
| `../app.py` | Streamlit entry. Three tabs, prototype disclosure, as-of line. Empty states until a snapshot and `investigate()` exist |
| `charts.py` | C8 `render(ChartSpec, ToolResult) -> Figure`, `table_fallback`, `ChartError`. Line, bar (ranked) and scatter. The other five types in README section 15 are not built |
| `components.py` | `kpi_row`, `trend_panel`, `priorities`, `copilot_panel`, `review_panel`, `scope_filters`, `fmt_value`. All take `contracts/models.py` types and compute no business number |
| `snapshot.py` | Reads `gold/active.json` (C2), read-only. Null IDs or a missing file mean "not published" |
| `theme.py` | Red/charcoal/neutral palette and the independent-prototype disclosure |
| `../services/ops_store.py` | C9 decision store: SQLite at `$AGRIINTEL_DATA_ROOT/ops/ops.sqlite`, append-only, idempotent on `request_id`, README section 17 state machine |
| `../.streamlit/config.toml` | Theme, usage statistics off |

**Inputs:** `ToolResult`, `ChartSpec`, `Recommendation`, `InvestigationResult`, `active.json`. **Outputs:** pages, Plotly figures, `ops.sqlite` rows.
**Rules the tests enforce:** plotted values equal the result's rows; nulls stay gaps; forecasts are dashed and labelled; mixed units, wrong build, bad columns and tool errors are refused with a table fallback; no application file imports `tests/` or mentions `fixture_`; decisions can't be edited or deleted; a retry never makes a second action.
**Verify:** `.venv/bin/python -m pytest tests/ui -q`; `AGRIINTEL_DATA_ROOT=$(mktemp -d) .venv/bin/streamlit run app.py` shows the empty states.
**Fixtures:** `tests/ui/fixture_results.py` only (invented data, never loaded by the app).
