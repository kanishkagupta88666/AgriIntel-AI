# Interface contracts between workstreams
Status: **proposed in P0.1 (2026-12-13), not implemented.** Takes effect when the project lead approves the launch plan. Owner: integration lead. Agents request changes; they don't edit this file.

Each contract names one producer. Consumers code against the contract and never import another workstream's internals.

## C0. Contract rulings needed before the branches integrate
P0.1 ran `validation.run` (ML branch) on the dev dataset (Data branch) for the first time. It failed 4 checks, which come from 2 causes. Proposed rulings:

| # | Disagreement | Evidence (dev build) | Ruling | Who changes |
|---|---|---|---|---|
| C0.1 | Opening stock: the generator writes a shipment row for it; validator rule R4 forbids one | 321 units, causing 3 of the 4 failures | Keep the shipment rows: they hold the true `received_on` and floor-plan expiry, which aging needs. The validator allows shipments received before `history_start` only for `opening_stock` units, linked to their `opening` movement | Validator |
| C0.2 | Engine hours must not fall over time for a unit; the generator draws each visit independently | 2,773 decreases in 17,965 readings | Generator defect. Give each unit one persistent usage rate so hours rise with age | Generator |
| C0.3 | Manifest keys: the generator writes `config_sha256`; R3 asks for `config_hash`, `history_start`, `history_end`, `inventory_age_basis`, `snapshot_weekday` | Keys absent | Add the missing keys; keep `config_sha256` and add `config_hash` with the same value. `inventory_age_basis` = `original`: transfers do not reset age (verified, 73,452 of 73,452 rows) | Generator |
| C0.4 | Targets stop at 2026-12, but scoring at 2026-10-31 needs Nov 2026 to Jan 2027 | Max target month 2026-12-01 | Also emit the 2027 plan (planned 2026-10-15, from sales through 2026-09-30) | Generator |
| C0.5 | `retail_usd` basis undeclared (R9) | Code writes price minus discount | Declare net of discount; targets use the same basis | Generator manifest |

## C1. Shared artifact location
- `AGRIINTEL_DATA_ROOT` points every worktree at one directory. Default: `data/` in the current checkout. For parallel work, set it to the main checkout's git-ignored `data/` folder.
- Only Agent 1 publishes to `gold/` and `models/`; only Agent 2 publishes to `index/`; only Agent 3 writes `ops/`.

## C2. Published snapshot (producer: Agent 1)
```
$AGRIINTEL_DATA_ROOT/gold/active.json            # atomically replaced pointer
$AGRIINTEL_DATA_ROOT/gold/<data_build_id>/warehouse.duckdb   # immutable, opened read-only
$AGRIINTEL_DATA_ROOT/gold/<data_build_id>/manifest.json
```
`active.json`: `data_build_id`, `as_of_date`, `risk_model_id`, `forecast_model_id`, `index_id`, `published_at`. Null IDs mean "not available yet", and consumers must handle that.

## C3. Scope and evidence envelope (Pydantic, `contracts/models.py`; the lead writes this before launch)
- **`Scope`**: `as_of_date`, `territory_id?`, `dealer_id?`, `product_family?`, `hp_band?`, `period_start?`, `period_end?`. Unknown IDs raise an error; they never return an empty success.
- **`EvidenceRecord`**: `evidence_id`, `evidence_class`, `metric?`, `value?`, `unit?`, `scope`, `source_kind`, `data_build_id`, `model_id?`, `doc_id?`, `chunk_id?`.
  - `evidence_class`: `observation`, `prediction`, `attribution`, `public_context`, `hypothesis`, `synthetic_policy`.
  - `source_kind`: `synthetic`, `public`, `assumption`.
  - `evidence_id` is deterministic: a hash of class, metric, scope and build ID. The same question gives the same ID in the dashboard and the Copilot.
- **`ToolResult`**: `rows`, `columns` (name, type, unit), `evidence[]`, `data_build_id`, `warnings[]`, `error?`.
- Also: `ModelPrediction`, `RetrievedPassage`, `Recommendation`, `ValidationResult`, `ChartSpec`, `InvestigationState` (README section 12).
- Undefined ratios are null with a warning, never 0.

## C4. Analytical service (producer: Agent 1, `services/metrics.py`)
Called directly by the dashboard and wrapped by the MCP server. All functions take `Scope` and return `ToolResult`.

| Function | First slice |
|---|---|
| `get_sales_metrics(scope, grain)` | Yes |
| `get_dealer_performance(scope)` | Yes |
| `get_inventory_health(scope)` | Yes |
| `predict_dealer_risk(scope)` | Yes: probability, forecast revenue, target, projected shortfall |
| `explain_prediction(prediction_id)` | Yes: top signed contributions |
| `rank_risks(scope, limit)` | Yes: ordered by exposure |
| `forecast_demand`, `compare_dealers`, `find_trade_candidates`, `simulate_scenario` | P0.5 to P0.6 |

Definitions that must not be mixed:
- **Headline risk:** rolling next 3 complete months after `as_of_date`. At 2026-10-31 that is Nov 2026 to Jan 2027. The UI must not call this "the quarter".
- **Calendar-quarter attainment:** realized to date plus forecast for the remainder, shown under its own label.
- **Projected shortfall** = max(target − point forecast, 0), in USD. Do not multiply it by the risk probability.

## C5. MCP tools (producer: Agent 2, `mcp_server/`)
- README section 14 names are final. First slice: `get_sales_metrics`, `get_dealer_performance`, `get_inventory_health`, `predict_dealer_risk`, `explain_prediction`, `search_knowledge`, `evaluate_action`.
- Tools are thin wrappers over C4, retrieval and the playbook; they define no metrics of their own.
- Transport is stdio. Agents call tools only through the protocol client.

## C6. Retrieval (producer: Agent 2, `rag/`)
`search_knowledge(query, knowledge_as_of, categories?, k=5)` returns `RetrievedPassage[]`.
- **Filters run before ranking**, not after fusion as `docs/rag/RAG_DESIGN.md` currently says.
- **`knowledge_as_of` defaults to `as_of_date`.** With a 2026-10-31 snapshot this excludes 2 of 21 documents (WASDE 2026-11-10 and Purdue 2026-11-03).
- **8 of 21 documents have no publication date** (Fendt, Massey Ferguson and Precision Planting pages). They stay retrievable for product questions, flagged `date_not_stated`, and can't support a time-based claim.
- **Simulated brands are fictional** (Fieldstar, Harvex, Terrafarm, Prairieline). Public Fendt, Massey Ferguson or PTx pages are context only and never prove compatibility for a simulated product.

## C7. Copilot entry point (producer: Agent 2, `agents/workflow.py`)
`investigate(question, scope, incident_id?) -> InvestigationResult`: `answer`, `route`, `evidence[]`, `passages[]`, `chart_specs[]`, `results{result_ref: ToolResult}`, `recommendation?`, `validation`, `trace[]`, `mode` (`llm` or `deterministic_fallback`).
- The trace holds real tool names, sanitized arguments, durations and errors.
- The UI must display `mode`.

## C8. Chart engine (producer: Agent 3, `ui/charts.py`)
`render(spec: ChartSpec, result: ToolResult) -> plotly Figure`
- Validates columns, units, build ID and forecast/actual semantics before drawing.
- Agent 2 emits `ChartSpec` only, with no Plotly code and no plotted values in the spec.

## C9. Operational store (producer: Agent 3, `services/ops_store.py`, SQLite)
- `record_decision(request_id, recommendation, decision, actor_role, reason, next_review_date?)`. The same `request_id` never creates a second action.
- Decisions are append-only, and transitions follow README section 17.
- Agent 2's code never writes to this store.

## C10. Playbook (producer: Agent 2, `config/playbook.json`)
- Versioned ACT-01 to ACT-10. First slice: ACT-03 (dealer performance discussion) and ACT-10 (review target or monitor). ACT-01 waits for `find_trade_candidates`.
- `evaluate_action` returns `verified`, `conditional` or `infeasible`, plus unresolved approvals.

## Order of dependency
```
C0 rulings + contracts/models.py + requirements   (integration lead, before launch)
  -> C2 snapshot + C4 sales/performance/inventory (Agent 1, first deliverable)
       -> C5 MCP wrappers                         (Agent 2; builds retrieval C6 meanwhile)
       -> dashboard KPIs                          (Agent 3; builds C8 and C9 meanwhile)
  -> C4 risk/explain/rank                         (Agent 1, second deliverable)
       -> C7 full investigation                   (Agent 2)
            -> Copilot chart + human review       (Agent 3)
```
