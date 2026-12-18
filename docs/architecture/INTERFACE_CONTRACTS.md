# Interface contracts between workstreams
Status: **C0 rulings decided and C3 implemented (2026-12-13); the other contracts are agreed but not built.** Owner: integration lead. Agents request changes; they don't edit this file.

Each contract names one producer. Consumers code against the contract and never import another workstream's internals.

## C0. Contract rulings
P0.1 ran `validation.run` (ML branch) on the dev dataset (Data branch) for the first time. It failed 4 checks from 2 causes. Reasons and alternatives: [ADR 0001](adr/0001-data-contract-rulings.md).

All five were approved by the project lead on 2026-12-13, C0.3 and C0.4 with clarifications that are included here.

| # | Ruling | Approval | State |
|---|---|---|---|
| C0.1 | **Opening stock keeps its historical shipment row.** A *historical receipt* is a shipment of an `opening_stock` unit with `received_on` before `history_start`. It supplies the acquisition date for aging. It is linked to the `opening` movement, never has a `receipt` movement, and is excluded from in-period wholesale units and revenue | Project lead | Validator done (`feat/ml-validation`). Generator already complies (321 of 321 units) |
| C0.2 | **Engine hours never decrease for a unit.** Meter resets are not modelled, so there is no exception today; adding one needs an explicit reset event in the contract and the validator first | Project lead | **Open defect:** 2,773 of 17,965 readings. Agent 1 fixes the generator; a strict xfail test guards it |
| C0.3 | **Two stock ages, and realistic transfers.** `inventory_snapshot.days_in_stock` is the total inventory age from original receipt; a transfer never resets it. New column `days_at_dealer` is the time held by the current dealer; it restarts on transfer. Some transfers must enter the destination's stock before they sell: at most 25% of units retailed after a transfer may sell on the transfer day (**the 25% is an assumption**). The manifest declares `config_hash` (same value as `config_sha256`, which stays), `history_start`, `history_end`, `snapshot_weekday` and `inventory_age_basis: "original"` | Project lead | **Open defect:** today 60 of 60 transfers sell the same day. Agent 1 fixes the generator; checks are in [PR #6](https://github.com/kanishkagupta88666/AgriIntel-AI/pull/6) |
| C0.4 | **Targets cover the forecast horizon.** The manifest declares `forecast_horizon_months` (3 today). Every dealer and family with a target in the last observed month also has one for each horizon month. From 2026-10-31 that means November 2026 to January 2027. A longer supported horizon extends the targets; there is no fixed end date. January uses the existing rule: planned 2026-10-15 from sales through 2026-09-30 | Project lead | **Open:** 118 January targets missing (7,080 rows become 7,198). Agent 1; checks in PR #6 |
| C0.5 | **`retail_usd` is net of `discount_usd`**, and `target_retail_usd` uses the same basis. List value = `retail_usd + discount_usd`. Declared in the manifest | Project lead | Agent 1 declares it; the generator already works this way |

**Wholesale revenue** = Σ `invoice_usd` of non-historical shipments, dated by `received_on`. On the current dev build that is $1,464,287,353.18. Including the 321 historical receipts ($64,337,355.67) would overstate it by 4.4%. Independent reference: `validation.checks.in_period_wholesale_usd`.

**Targets are plans, not observations.** A target month after `as_of_date` has no sales and no attainment. Services return its attainment as null with a warning. A chart or answer must never show a future target as an actual or a realized result. Keep `planned_on`, and never use a target whose `planned_on` is after the scoring date.

**Stock age in use.** Aging thresholds and ACT-01 use total age, because that is how long the capital has been tied up. `days_at_dealer` explains who has held the unit; don't present one as the other.

**Who may edit the validator:** only the integration lead. Agent 1 builds the data that it judges.

## C1. Shared artifact location
- `AGRIINTEL_DATA_ROOT` points every worktree at one directory. Default: `data/` in the current checkout. For parallel work, set it to the main checkout's git-ignored `data/` folder.
- The default is right for tests; the launch commands set the shared folder. Never publish a build there that failed validation.
- **One canonical folder:** `~/Projects/AgriIntel-AI/data`, git-ignored. Every snapshot, model and index is named by its `data_build_id`, `model_id` or `index_id`.
- **Published snapshots are immutable.** Agent 1 builds in a staging folder, validates, makes the files read-only, then replaces `active.json` in one step. A correction is a new build ID, never an edit.
- **Agents 2 and 3 only read** `gold/` and `models/`: open DuckDB with `read_only=True` and keep one build ID for the whole request. They never open Agent 1's working files in `AgriIntel-Data/data/`.
- Only Agent 1 publishes to `gold/` and `models/`; only Agent 2 publishes to `index/`; only Agent 3 writes `ops/`.

## C2. Published snapshot (producer: Agent 1)
```
$AGRIINTEL_DATA_ROOT/gold/active.json            # atomically replaced pointer
$AGRIINTEL_DATA_ROOT/gold/<data_build_id>/warehouse.duckdb   # immutable, opened read-only
$AGRIINTEL_DATA_ROOT/gold/<data_build_id>/manifest.json
```
`active.json`: `data_build_id`, `as_of_date`, `risk_model_id`, `forecast_model_id`, `index_id`, `published_at`. Null IDs mean "not available yet", and consumers must handle that.

## C3. Scope and evidence envelope (Pydantic, `contracts/models.py`: implemented, 18 tests)
- **`Scope`**: `as_of_date`, `territory_id?`, `dealer_id?`, `product_family?`, `hp_band?`, `period_start?`, `period_end?`. Unknown IDs raise an error; they never return an empty success.
- **`EvidenceRecord`**: `evidence_id`, `evidence_class`, `metric?`, `value?`, `unit?`, `scope`, `source_kind`, `data_build_id`, `model_id?`, `doc_id?`, `chunk_id?`.
  - `evidence_class`: `observation`, `prediction`, `attribution`, `public_context`, `hypothesis`, `synthetic_policy`.
  - `source_kind`: `synthetic`, `public`, `assumption`.
  - `evidence_id` is deterministic: a hash of the whole record except value and unit, so two models never share an ID. The same question gives the same ID in the dashboard and the Copilot.
- **`ToolResult`**: `rows`, `columns` (name, type, unit), `evidence[]`, `data_build_id`, `warnings[]`, `error?`.
- **Also:** `Column`, `RetrievedPassage`, `ChartSpec`, `Recommendation`, `ValidationResult`, `TraceEvent`, `InvestigationResult`.
- **Enforced by the types:** `evidence_id` is derived and can't be set by hand; model evidence needs a `model_id`; public context needs a document and chunk; rows match declared columns; one build per result; a `verified` recommendation has no open approvals; failed validation can't carry a recommendation.
- `InvestigationState` is LangGraph's internal state, so Agent 2 defines it in `agents/`. A model prediction is a `ToolResult` whose evidence has class `prediction`.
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
| `rank_risks(scope, limit)` | Candidate: provisional expected-shortfall score descending, including low-actionability dealers |
| `rank_priorities(scope, limit)` | Candidate: priority-2.0 actionable review queue |
| `forecast_demand(scope)` | P0.3: territory x family x 1–3 month unit forecast |
| `compare_dealers(scope, dealer_ids?)` | P0.3: trailing 12-month dealer comparison |
| `get_crm_stage_metrics(scope)` | P0.3: open funnel, win rate and median win cycle |
| `find_trade_candidates(scope, limit)` | P0.3: feasibility-checked voluntary proposals |
| `review_allocation(scope, limit)` | P0.3: forecast versus stock and planned allocation |
| `simulate_scenario(scope, price_change_pct, rate_change_points)` | P0.3: assumption-based what-if |
| `list_scores(scope, kind, limit)` | P0.3: replacement, aftermarket, PTx and conversion opportunities |
| `list_growth_opportunities(scope, limit)` | P0.3: gross opportunity ranking |
| `list_inactive_customers(scope, limit)`, `list_anomalies(scope, limit)` | P0.3: win-back review and monitor-only anomalies |

Definitions that must not be mixed:
- **Headline risk:** rolling next 3 complete months after `as_of_date`. At 2026-10-31 that is Nov 2026 to Jan 2027. The UI must not call this "the quarter".
- **Calendar-quarter attainment:** realized to date plus forecast for the remainder, shown under its own label.
- **Projected shortfall** = max(target − point forecast, 0), in USD. Do not multiply it by the risk probability.

## C4.1 P0.3 model and opportunity contracts
- [Independent re-verification](../ml/ML_READINESS_INDEPENDENT.md) permits limited integration of 5972952 with s42-v2-a3ef88e10f7e. Use the [isolated preview](../sessions/2026-12-16_independent-ml-closure.md). Before reusing a mart, verify its trusted manifest and database digests plus build, origin, model, applicability and policy checksum identity. Reject missing or incompatible content even when the directory name matches.
- Accept finite real price changes within ±15% and rate changes within ±3 percentage points, inclusive. Reject booleans, invalid types, out-of-range and nonfinite price and rate inputs before scenario aggregation. Invalid inputs must produce no estimates or evidence.
- Include applicability_id and policy_sha256 in cache and mart dependencies. A rejected version must never return a warm response. Preserve withheld nulls in serialized exports.
- Replacement uses prediction evidence and ranker identity. The population argument accepts all, no_family or no_open. Limit counts customer-family rows. Deduplicate before a customer review budget. Exclude replacement from qualified growth. Parts propensity does not cover service.
- historical_review(scope, limit) returns withheld customers ordered by descending 36-month spend then ascending customer ID. Apply scope before the limit. Exclude likelihoods and predictive contributions. Refuse withheld explanations.
- The corrected candidate serves Poisson territory demand and absolute-error revenue. Historical Tweedie study numbers must not be attributed to the served forecast. Anomaly prompts remain monitor-only.
- `demand_model_id` names the territory x product-family unit-demand model. It is a required active pointer for `forecast_demand`; forecasts cover the next 1–3 complete months after `Scope.as_of_date`.
- `opportunity_bundle_id` names one immutable opportunity-bundle folder. `Scope.as_of_date` must equal the bundle origin exactly.
- A model is compatible only when `data_build_id` appears in `compatible_data_build_ids`; cards and model artifacts must be checksummed and match the active snapshot.
- `forecast_demand` returns units, not USD or manufacturer wholesale; every interval is an empirical 80% interval and must carry horizon and model ID.
- `compare_dealers` uses the trailing 12 complete months through `Scope.as_of_date`; target attainment is null for a zero or unavailable matching target.
- `find_trade_candidates` returns proposals, not executed transfers. It must pass donor stock, receiver shortfall, brand, product-launch, duplicate-unit and positive-benefit feasibility checks.
- `review_allocation` compares stock plus planned allocation to forecast next-three-month units. Use units and a documented short/surplus threshold.
- `simulate_scenario` is assumption-based. Price/rate limits and elasticities come from the versioned assumption set; it carries `scenario_estimate` evidence and never implies measured causal response.
- `list_scores` ranking is task-specific and never substitutes one probability for another. PTx unknown compatibility must abstain.
- `list_growth_opportunities` reports gross potential, probability and expected gross value; it is not incremental revenue or uplift.
- `get_crm_stage_metrics` uses quoted product for product-family scope and quoted value for gross pipeline value. A won/lost stage event known after the origin is excluded.
- `explain_prediction(prediction_id, top)` returns a stable prediction ID, model ID, build ID, base value, signed contributions and an additivity check.
- Candidate rule `priority-2.0` orders the queue by gate status then provisional expected_shortfall_score. Preserve gate_status, urgency, actionability (pipeline coverage), review_reasons and prediction_id. Never multiply exposure by urgency, coverage or miss probability. Never expose weighted=True through downstream tools.
- Consumers must label projected_shortfall_usd as the monetary estimate. The legacy risk field expected_shortfall_usd is an ordering score only. Show gross pipeline separately. Distinguish share of all realized shortfall from share of the top-K oracle. Never sum overlapping horizons.
- Require applicability_id in snapshot and cache identity. Preserve applicability and applicability_reason, missing probabilities and fallback warnings. Keep withheld customers available for separate historical-value review. PTx provides compatibility evidence only.
- `explain_score(scope, kind, record_key)` and `explain_forecast(kind, key)` may return explanation_unavailable. Preserve evidence identity and scale. Revenue uses prediction_id and demand uses as_of|territory_id|product_family|horizon. Downstream tools and UI must preserve these distinctions after approval.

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
- The integrated caller supplies a cancellation event and a deadline to the pinned workflow. React shares one tab history across both surfaces. A scoped, expiring review ticket needs a current validated result, evidence and an on-disk trace.

## C8. Chart engine (producer: Agent 3, `ui/charts.py`)
`render(spec: ChartSpec, result: ToolResult) -> plotly Figure`
- Validates columns, units, build ID and forecast/actual semantics before drawing.
- Agent 2 emits `ChartSpec` only, with no Plotly code and no plotted values in the spec.
- Product dispatches line, bar, scatter, heatmap, funnel, signed SHAP, waterfall and before/after. For CRM the adapter reconciles current counts and stage-specific evidence with C4, orders lead, quote and negotiation and uses a funnel only for non-increasing complete stages. A waterfall needs an independently supplied total.

## C9. Operational store (producer: Agent 3, `services/ops_store.py`, SQLite)
- `record_decision(request_id, recommendation, decision, actor_role, reason, next_review_date?)`. The same `request_id` never creates a second action.
- Decisions are append-only, and transitions follow README section 17.
- Agent 2's code never writes to this store.
- Integrated C9 links a proposal to its immutable investigation receipt. `approve`, `assign_owner` and `complete` require a trusted gate, authenticated context, verified feasibility and no open approvals. Only an authenticated finance event can resolve the target review prerequisite. `revalidate` is a separate manager event. Fresh tool checks and ledger writes share one transaction. See [simulation limits](../handover/FINAL_DEMO.md).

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
