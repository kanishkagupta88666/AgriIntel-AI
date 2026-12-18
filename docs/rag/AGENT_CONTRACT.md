# Investigation request and response contract

For the product integration (Codex). Status: implemented by this workstream, **not independently verified**. The types are the existing ones in `contracts/models.py`; no contract file changed.

## Call

```python
from agents.workflow import investigate
result = investigate(question, Scope(as_of_date=date(2026, 10, 31)), incident_id=None,
                     on_progress=lambda stage, detail: None)
```

| Input | Meaning |
|---|---|
| `question` | Free text. A dealer (`D0015`) or territory (`T02`) ID in it narrows the scope |
| `scope` | `as_of_date` is required and is also the knowledge date for documents. `product_family` or `hp_band` disables the dealer forecast path |
| `on_progress` | Stages: `route`, `query_agent`, `context_agent`, `recommendation_agent`, `answer`, `validate`, `done` |

**Environment of the calling process**

| Variable | Value |
|---|---|
| `AGRIINTEL_RUNTIME` | Checkout of the reviewed runtime (`5972952` or `ac5770c`), clean. Unset: this repository's services (v1a.2 and tests) |
| `AGRIINTEL_DATA_ROOT` | With a runtime: the isolated root from `python -m mcp_server.v2_root <runtime> <warehouse>`, with its own published index (`python -m rag.build`) |
| `GEMINI_API_KEY` | From `.env`. Never passed to the MCP server. Absent: deterministic fallback |
| `GEMINI_MODEL` | Optional; default `gemini-3.1-flash-lite` |

Only the MCP server subprocess imports the runtime. The caller keeps this repository's `contracts`; `ToolResult` and `EvidenceRecord` are identical in both.

## Response: `InvestigationResult`

| Field | How to read it |
|---|---|
| `route` | `knowledge`, `data`, `investigation`, `abstain` |
| `mode` | `llm`: a model wrote `answer` and it passed validation. `deterministic_fallback`: no model text; label it as such |
| `validation` | **Check `passed` first.** `false` always comes with `route="abstain"`, `recommendation=None`, no charts, and `failures` |
| `answer` | Text to display |
| `evidence` | `EvidenceRecord`s with `evidence_class`: `observation`, `prediction` (provisional), `attribution` (describes the model), `synthetic_policy`, `public_context` |
| `results` | `ToolResult` per tool. For an investigation: `rank_risks` (only when no dealer was named), `get_dealer_performance`, `get_inventory_health`, `predict_dealer_risk`, `explain_prediction` |
| `chart_specs` | `result_ref` names a key of `results`; `x`/`y` are column names. Values come only from that result |
| `recommendation` | One playbook action, `verified` or `conditional`, with open approvals. Synthetic sample policy; nothing is executed |
| `passages` | Public passages with `published_on` (`None`: no date stated) |
| `trace` | Router (with a `request_id`), each MCP call with arguments and duration, the signal check, the model call (model, tokens, retries, timeouts), validation |

**Timing:** a tool call times out at 30 s and is not retried; a broken connection is retried once. A model call has a 45 s timeout, one retry, and at most two regenerations, so the worst case is well over the 90 s that `ui/copilot.py` currently allows.

**Errors:** an unknown dealer or unsupported scope raises (the tool's refusal is not turned into an answer). A refused model forecast leaves an observed-only investigation that says so.

**Not persisted:** there is no investigation store; the caller saves what it needs.

## P0.4 remediation changes (2026-12-17)

- `investigate(..., deadline_s=75)`: the run stops itself and returns a result; set `AGRIINTEL_TRACE_DIR` to keep one JSON trace per request.
- Refusal: `route="abstain"`, `validation.passed=true`, answer begins `NOT ANSWERED.` Tool failure or deadline: the same with `passed=false`.
- `results` keys: `ranking` (top five by the requested statistic over all dealers), `rank_risks` (priority score), `get_dealer_performance`, `get_inventory_health`, `predict_dealer_risk`, `explain_prediction`, `attribution_features` (SHAP chart source without base value and margin), `get_sales_metrics`, or one of `forecast_demand`, `compare_dealers`, `simulate_scenario`, `find_trade_candidates`, `find_growth_opportunities`, `query_metrics`, `get_action_outcomes`.
- `recommendation` is one action (`verified` before `conditional`); it is null after a failed check or model failure. Conditional and inapplicable actions are listed in `answer`.
- Charts: `bar`, `shap`, `line`; titles carry the actual period or forecast window.

## Backend completion (2026-12-17)

`investigate(..., advisor=None, cancel=None)`. Added `results` keys, the progress stages, the trace summary and the chart column roles are in [the backend handover](../handover/INTELLIGENCE_BACKEND_HANDOVER.md), sections 7 and 8. A dealer question without a dealer returns a clarification (`abstain`).
