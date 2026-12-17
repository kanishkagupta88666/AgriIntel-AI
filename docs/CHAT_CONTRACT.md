# Chat and chart contract

Shared by the React client (`frontend/src`) and the adapter (`frontend/server.py`, `frontend/context.py`). Change it only through the integration lead.

## Chart keys

The server owns every chart. The client sends back only the opaque `ref`, never values.

| Key | Business title | Source feed | Classification | Period shown |
| --- | --- | --- | --- | --- |
| `Retail` | Sales vs. Target | `sales` | Observed | Dashboard period |
| `regions` | Regional Sales Performance | `dealers`, summed by territory | Observed | Dashboard period |
| `gaps` | Dealers Below Target | `dealers` | Observed | Dashboard period |
| `outlook` | Revenue Outlook | `history` and `risks` | Observed and forecast | History, then forecast window |
| `aging` | Ageing Inventory | `inventory` | Observed | Snapshot date |

- `history` is a feed of complete months for the trailing 12 months in the current territory and dealer scope, with the columns of `sales`.
- `outlook` compares equal three-month totals: past windows from `history`, then one forecast window that is the sum of dealer point forecasts in `risks`. Show no interval for the sum, because dealer intervals cannot be added. State how many dealers the sum covers. Omit the chart when a product family is selected or any dealer in scope has no forecast.
- `aging` shows units on hand by age range only if the data supports it. Otherwise aged units by product family.
- Existing keys (`Wholesale`, `forecast`, `bridge`, `shap`, `funnel`, `risk`, `probability`, `parts` and others) keep their meaning on specialized pages.

## POST `/api/ask`

Request: the existing `scope`, `build`, `question`, `chart` (a `ref`) and `request` (for cancel), plus:

| Field | Type | Meaning |
| --- | --- | --- |
| `conversation` | string, up to 64 | Token from the previous response. Empty starts a new conversation |
| `page` | string, up to 32 | Current page name, such as `Overview` or `Inventory` |
| `focus` | string, up to 32 | Dealer or territory ID the user clicked. Checked against the allowed options |

The client never sends earlier answers. The server keeps bounded conversation state under the unguessable token.

Response: the existing fields (`answer`, `brief`, `route`, `mode`, `validation`, `charts`, `tables`, `evidence`, `passages`, `trace`, `limitations`, `recommendation`, `ticket`), plus:

| Field | Type | Meaning |
| --- | --- | --- |
| `conversation` | string | Send with the next question |
| `context` | `{page, chart, metric, period, territory, dealer, family, forecast_window, data_date}` | What the answer used. Missing values are null |
| `scope_changed` | boolean | The filters differ from the previous turn, so older figures were dropped |
| `clarification` | `{question, options: string[]}` or null | The reference was ambiguous. An option is sent as the next question |
| `suggestions` | string[], up to 3 | Follow-up questions this scope can answer |
| `usage` | `{tokens_in, tokens_out, latency_ms, estimated_cost_usd}` | Null tokens on the deterministic path |

`brief` is the text to show by default, already in compact business format. `answer` is the full record. `mode` is `llm` or `deterministic_fallback`. The client must not describe a fallback as live AI. Every field is optional for the client, so saved fixtures keep working.

Errors: HTTP 409 and 413 carry `{"error": string}`. HTTP 429 carries a `Retry-After` header. An expired conversation token starts a new conversation and is not an error.

## File ownership in the final build

| Owner | Files |
| --- | --- |
| Cloud | `deploy/**` |
| Product | `frontend/src/**`, `frontend/index.html`, `frontend/figures.py`, `frontend/preview.py`, `frontend/test_product.py` chart tests |
| Intelligence | `frontend/server.py`, `frontend/context.py`, `frontend/agent_runtime.py`, `frontend/test_context.py`, the agent repository |
| Lead | `README.md`, `PROGRESS.md`, `CHANGELOG.md`, this file, merges, final image and final evaluation |
