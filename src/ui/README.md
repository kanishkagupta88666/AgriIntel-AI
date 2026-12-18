# Commercial product workspaces

Run `python -m streamlit run src/app.py` from the repository root with the project environment active. Set `AGRIINTEL_DATA_ROOT` to the existing publication root. Use `python -m pytest tests/ui tests/services tests/contracts tests/e2e -q -rs` with Playwright and Chromium. Set `PLAYWRIGHT_CHROMIUM_EXECUTABLE` for a system browser. Browser captures 01–09 in docs/screenshots use invented test records or empty states. Files 10–12 are earlier session evidence.

| Module | Responsibility and verification |
| --- | --- |
| app.py, theme.py, components.py | Shared filters, navigation, disclosure, KPI layout, exports and review controls. Check desktop and phone widths in tests/e2e. |
| snapshot.py, data.py, health.py | Read active.json, read-only dimensions, C4 results and public manifests. Compare the last three completed months to independent SQL in tests/ui/test_data.py. A missing validation manifest means unknown status. |
| pages.py, outlook.py | Observed commercial metrics and separate provisional dealer forecasts. Ranking uses C4 projected shortfall. The waterfall reconciles target less forecast to positive shortfall within cent rounding. SHAP excludes margin and base summary rows. Check model IDs and build before display. |
| charts.py, charts_extra.py | Line, ranked bar, scatter, heatmap, funnel, SHAP, waterfall and before/after renderers. Shared ChartSpec accepts the first three. The others consume named columns. CRM still needs approved stage counts. CSV carries build identity. HTML requires Plotly CDN access. |
| copilot.py | Discover agents.workflow.investigate, enforce timeout and label fallback. Unset AGRIINTEL_INVESTIGATE_ENTRY outside controlled tests. The invented browser answer exercises navigation only. |
| services/ops_store.py | Append-only decisions, outcomes, feedback and notifications in ops/ops.sqlite. A modified decision stays locked across deferral until OpsStore.revalidate receives a verified result from a trusted evaluator for that edit. C5 evaluator wiring is pending. Feedback remains pending review. |
| automation/ | Morning observations, policy alerts and scheduled runs. See [operations](../automation/README.md). Historical replay reads dealer aggregates with an earlier cutoff. It never dispatches or estimates causal uplift. |

Only one immutable Gold build is allowed per request. No physical storage partitions, labels, model splits or publication responsibilities change here. CSV, figures and notifications are outputs for inspection. The application never trains models or writes analytical data.

Decision & Impact also replays the proposal ledger through a UTC date. It filters on record time, completion, measurement date and elapsed horizon. A late entry is invisible at earlier cutoffs. This view is separate from the dashboard's commercial replay.

## Presentation and visual checks

See [design system and research](../../docs/architecture/UI_DESIGN_SYSTEM.md) for measured references, optional authorized logo configuration and comparisons. Edit colors and spacing in tokens.py, component styles in product.css, chart styling and navigation in theme.py. The fonts folder contains licensed Latin subsets and notices. Browser runs now save new evidence in docs/screenshots/connect/after and leave earlier captures intact. Run `python -m pytest tests/e2e/test_design.py -q` to exercise desktop, tablet and phone sizes. The optional progress callback forwards backend status only. Use session history to re-open questions, and confirm the current filters before asking again.

## Navigation and evidence

The ten destinations in `theme.ROUTES` share one shell and one set of filter keys. Use Overview to return to the Command Center. A priority dealer or selected grid row sets both territory and dealer. Sales range controls change the plotted window only. All includes future plans. The CSV retains the source series. The Forecasts view presents provisional model evidence only when the matching services return it. The bell opens scoped monitoring without dispatching messages.

The default phone rail shows icons. Toggle navigation to show labels or close the overlay. Desktop starts expanded. The app uses the bundled Roboto variable font, Streamlit Material icons and Plotly. Changes to Streamlit require a new browser pass because widget markup and canvas rendering may change. See the [visual comparison](../../docs/architecture/UI_DESIGN_SYSTEM.md#connect-shell-review).
