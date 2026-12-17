# Session 2026-12-18 · feat/final-ui · dashboard and chat

Agent: Claude (product engineering). Branch: `feat/final-ui`. Scope: `frontend/src/**`, `figures.py`, `preview.py`, `COMPONENTS.md`, chart tests in `test_product.py`, `finance.test.mjs`. `server.py`, `context.py`, `agent_runtime.py`, `deploy/**` and services are untouched.

## Changes
- **Charts (Python).** `figures.py` builds the five contract charts: `Retail` (actual line plus dashed target), `regions` (revenue against target by territory, summed from `dealers`), `gaps` (8 horizontal bars), `outlook` (equal three-month totals, history solid, forecast amber and hatched, no interval, dealer coverage stated, omitted if a family is selected or any dealer lacks a forecast) and `aging` (aged units by product family, because the feed has no age ranges). The territory heatmap and stock-age scatter are gone. `preview.py` adds the `history` feed (trailing 12 complete months, territory and dealer scope, family cleared). Service charts use business titles and the shared actual/forecast colours.
- **Formatting.** `finance.ts` is the one place for compact currency, exact currency, percent (one decimal), counts, dates, "8.5% above target" and tooltip text. Charts carry `meta.money` so horizontal and vertical axes both get compact ticks. Exact values stay in tooltips (and CSV and tables are unchanged in the export).
- **Chat.** `chat.tsx` holds one conversation shared by the Chat drawer and the Copilot page. It shows newest-at-bottom messages, loading with Cancel, errors with Try again, 429 `Retry-After`, clarification options, follow-up suggestions, expandable Sources, a collapsed Details area (validation, method, agents, evidence IDs, usage, trace, full record) and a discreet provenance line ("Rule-based answer from dashboard data" for `deterministic_fallback`, "AI-assisted answer" for `llm`). A chart chip and a focus chip are removable; a filter change keeps the conversation and adds a visible divider. `ask.ts` is the only code that knows the new request fields (`conversation`, `page`, `focus`).
- **Interaction.** Each chart has "Ask about this chart". Clicking a dealer or territory bar, or choosing it in the keyboard-accessible select, offers "Ask about D0088" and sets `focus`. Escape closes the drawer and returns focus to the Chat button.
- **Pages.** Overview has exactly five charts. Dealers: gaps and regions. Inventory: aging. Forecasts: outlook and top projected shortfalls. Growth, CRM and Market keep one chart each. Raw feed warnings moved into a collapsed "Data notes". Snake_case values are shown as words. The Data sources dialog states: synthetic commercial data, independent project, not affiliated with AGCO.

## Design reasons
Teal (actual), slate (target, dashed or pale) and amber hatched (forecast) are used in every chart. The approved teal fails the validator's chroma floor only; pair separation against amber passes, and dash and hatch give a second encoding. Charts are read, not explored, so zoom and the mode bar are off. The old request fields stay valid, so a backend that predates the contract keeps working: a 409 on the first question triggers one retry without the new fields, remembered per tab.

## Commands and results
- `npm --prefix frontend run build` passes (tsc and vite).
- `node frontend/finance.test.mjs` passes (formatting, tooltips, adapter with the new fields removed, 429 and 409 handling).
- `pytest frontend/test_product.py frontend/test_context.py`: 17 passed, run with the Product venv and the cached headless Chromium 1255. New tests: aggregates equal the `kpis` totals, the outlook sum, omission cases.
- Live check against the demo runtime on port 3101: regions revenue and target equal the `kpis` totals in three scopes; the outlook is omitted for a product family; no horizontal scroll at 1440, 1024 and 390.
- Changed existing tests: the browser test no longer expects Retail/Wholesale tabs on Overview, uses the new accessible names for Ask and Expand, reads `.bubble > .answer`, expects "Pending review" (was `pending_review`) and tolerates the single 409 from the old backend.

## Limits
- Today's backend rejects the new request fields once per tab (one console 409). Server-side `focus` handling is not exercised until the Intelligence branch merges: with the old backend, asking about a dealer bar on Overview abstains because the scope does not name the dealer.
- `server.py` still labels chart classification and source evidence IDs for `regions` and `outlook` from the `sales` feed; the client overrides the outlook label.
- Territory and dealer names are IDs, because no feed provides names.
- Screenshots (ignored by Git) are in `logs/screens/`.

## Follow-up (coordinator review)
- Ranked service charts (risk, probability, parts, history, quotes, territories, units) now sort every feed row by the measure before cutting (8 for risk and probability, 10 otherwise) and draw horizontal bars with the compact value at the bar end. A test uses a feed whose stored rank differs from its dollar order. Feeds capped at 20 rows say "among the listed". The Priority review card says it is ordered by review priority, not by amount.
- Territory names come from the `market` feed (`name`), remembered client-side because a filter narrows that feed. "Corn Belt (T01)" appears in the regional chart, filter, tables, tooltips and chat; dealers keep IDs. Data sources says the geography is synthetic.
- Risk and forecasts has one dealer ranking (chance of missing target, forecast revenue, target, projected shortfall, review status) merged from `risks` and `priorities`; the other columns, the review-queue fields and a full CSV sit under "All columns". Demand, inventory, growth, CRM and market tables use the same plain-header pattern. CRM shows open opportunities by stage and the win rate in words. Feed warnings are in Data notes.
- Header reads "Data through Oct 31, 2026"; age and freshness are in Data sources; the Through filter shows "Oct 2026".
- Chat is a non-modal side panel at 1100 px and wider (dashboard stays visible and usable, Escape and a close button, focus returns to the Chat button); below that it is a full-screen sheet. A filter change while it is open adds the divider. Empty chat offers at most three suggestions chosen for the chart or page.
- Target bars use a light slate fill so the legend swatch matches the bar.
- Test changes: `test_service_chart_selection` now expects ranked horizontal bars (it expected the first ten rows in feed order); new `test_risk_views_ignore_the_stored_rank`. finance.test.mjs covers bar-end labels, month labels and territory relabelling.
- Operational note: the demo server drains on SIGTERM, so a restart needs to wait for the port to free; an earlier restart had left the old process serving stale Python.
