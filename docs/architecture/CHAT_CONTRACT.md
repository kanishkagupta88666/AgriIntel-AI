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

### Recommendation explanation and review

When the answer carries a `recommendation`, it also has:

| Field | Type | Meaning |
| --- | --- | --- |
| `recommendation.explanation` | object | Why the action was suggested, read only from the same investigation's results (below) |
| `recommendation.reviewable` | boolean | The recommendation may be sent to the Decision Center now |
| `recommendation.review_blockers` | string[] | Plain reasons it may not, such as infeasible, an approval this app cannot record, missing trace or evidence, or already in the Decision Center. Empty when reviewable |

`explanation` is `{why, evidence: [{label, value, source}], benefit: {text, projected: true, amount_usd} | null, feasibility: {status, detail}, approvals: string[], limitations: string[]}`. Every value comes from the investigation's tool results (`get_dealer_performance`, `predict_dealer_risk`, `explain_prediction`, `get_inventory_health`, `action_assessment`, `find_trade_candidates`) or the recommendation itself. `benefit.amount_usd` is set only when a tool supports a benefit amount (today only dealer trade candidates). Otherwise it is null and `text` names the projected shortfall as exposure, not recovered money. Benefits are always projected.

`ticket` is present only when `reviewable` is true. The client shows an enabled review button only then, and shows `review_blockers` otherwise. Send `/api/submit` with `{build, scope, ticket}`. The scope must equal the scope of the question. The ticket expires after 30 minutes and belongs to the session that asked. Responses: `{saved: true, proposal}`, or `{saved: false, existing: true, proposal, status}` when that proposal is already in the Decision Center.

A follow-up such as "Why was this suggested?" or a bare "Why?" straight after a recommendation means that recommendation. The server keeps its action ID in the conversation, runs the check again, and answers with the explanation when the same action still comes out (`context.metric` = `Recommendation explanation`). If a fresh check no longer gives it, the answer says so and carries no recommendation.

## POST `/api/dashboard`: Decision Center

`decision_mode` is `"sandbox"` or `"owner"`. Each `queue` item keeps the existing proposal fields (`proposal_id`, `to_state`, `recommendation`, `history`, `outcomes`, `feedback`, `chart` and the rest) and adds:

| Field | Type | Meaning |
| --- | --- | --- |
| `dealer_id`, `dealer_name` | string | Synthetic dealer ID, and the ID with its territory name |
| `issue` | string | The commercial issue in one line, as measured and forecast at proposal time |
| `action_id`, `action_name` | string | Playbook action |
| `explanation` | object | As above. `feasibility` and `approvals` reflect the current state |
| `priority` | string or null | Place on the provisional review list |
| `estimated_impact` | `{amount_usd, label: "Projected", basis}` | Projected figure from the proposing investigation. Never a result |
| `status` | string | `pending_review`, `approved`, `rejected`, `deferred`, `in_progress`, `outcome_recorded` or `closed` |
| `approvals` | `[{name, status}]` | Open approvals (`pending` or `resolved`) and the regional manager decision (`pending`, `approved`, `rejected`, `deferred`). Sandbox names end with "(simulated reviewer)" |
| `outcome` | `{metric, baseline, follow_up, unit, observed_on, label}` or null | The latest measurement a reviewer typed in. `label` is always "Simulated outcome (entered by reviewer)". Nothing is generated |
| `sandbox` | boolean | The item lives in the visitor's sandbox ledger |
| `allowed_events` | string[] | `/api/decision` events that the safeguards allow now. `approve` appears only for verified feasibility with no open approval and no pending revalidation. The server checks every event again |

Show pending (`pending_review`, `deferred`), decided (`approved`, `rejected`, `in_progress`) and outcomes (`outcome_recorded`, `closed`) as separate sections. Show `estimated_impact` and `outcome` under different labels.

## POST `/api/decision`

The body fields are unchanged: `proposal`, `event`, `reason`, `request`, plus `consent: "on"` for approve, `review` for defer, `owner` for assign_owner and the measurement fields for outcome. Lifecycle: approve, assign_owner, complete, review_outcome, outcome, close. Reject, defer, reassess and cancel follow the ledger's transitions.

## Sessions and the portfolio sandbox

`Product.handle(action, body, credential="", session=None)`. The HTTP layer passes a signed anonymous session ID as `session` (16 to 256 characters of `A-Za-z0-9._:-`).

- With `session` and no valid role key, submit, decision, outcome, queue and notifications use that session's own disposable SQLite ledger. It lives in a private temporary folder, expires after 2 hours without use, and is limited to 64 sessions and 20 proposals or about 2 MB each. Reading creates no ledger. No role key is needed. The visitor acts as a labelled simulated reviewer, and the ledger reason records "Simulated reviewer (portfolio sandbox)". Every other safeguard still runs: the stored receipt and trace, a fresh read-only feasibility check, the finance resolution before revalidation, and consent. Sandbox ledgers are never read by monitoring and never cause Slack or any other external write.
- With a valid `X-Review-Key`, or without `session`, the durable owner ledger and its role checks apply as before.

Errors: HTTP 409 and 413 carry `{"error": string}`. HTTP 429 carries a `Retry-After` header. An expired conversation token starts a new conversation and is not an error.

## File ownership in the final build

| Owner | Files |
| --- | --- |
| Cloud | `deploy/**` |
| Product | `frontend/src/**`, `frontend/index.html`, `frontend/figures.py`, `frontend/preview.py`, `frontend/test_product.py` chart tests |
| Intelligence | `frontend/server.py`, `frontend/context.py`, `frontend/agent_runtime.py`, `frontend/test_context.py`, the agent repository |
| Lead | `README.md`, `docs/project/PROGRESS.md`, `CHANGELOG.md`, this file, merges, final image and final evaluation |
