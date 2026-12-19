# Intelligence backend handover to Codex (application integration)

> **Historical record.** The Product-owned items marked blocked here were completed and the backend is deployed. It is still not independently verified. Current state: [final handover](FINAL_PROJECT_HANDOVER.md).

Branch `fix/p04-remediation`, 2026-12-17. **Not independently verified.** Entry point: `agents.workflow.investigate`.
Sales, dealer, customer and stock data are SYNTHETIC; public documents are real; the playbook is a sample policy.

## 1. Status

| Area | Status |
|---|---|
| Three agents on a typed shared state, conditional routing, bounded feedback, side-by-side data and research | Implemented, developer-tested |
| 15 MCP tools, ten playbook actions, fail-closed validation, deadline, caller cancel, traces | Implemented, developer-tested |
| Charts | Implemented; product renderer draws only line, bar and scatter as intended (section 8) |
| Model classifier, relevance screen, per-agent models | Implemented; the classifier is tested with a fake only, no live journey triggered it |
| Intent understanding, conflicting-source detection, table fidelity in documents | Partial or missing |
| Decision-store prerequisite enforcement, browser tests | **Blocked, Product** ([handoff](P04_PRODUCT_HANDOFF.md)) |
| Answer correctness, evidence support, citation correctness, feasibility accuracy, judge agreement, 50/136 runs | **Unverified**: no reviewed labels, full runs not made |

## 2. Graph

```mermaid
flowchart TD
  S([start]) --> route
  route -->|refused or needs clarification| finalize
  route -->|documents| context
  route -->|data or investigation| query
  route -->|data plus public context| qp[query_parallel] & cp[context_parallel]
  qp & cp --> answer
  query -->|investigation| context
  query -->|data| answer
  query -->|follow-up served| recommend
  query -->|nothing found| finalize
  context -->|dealer with action| recommend
  context --> answer
  recommend -->|needs analytics, once| query
  recommend -->|needs context, once| context
  recommend --> answer
  answer --> validate
  validate -->|unsupported, up to 2 retries| answer
  validate --> finalize --> E([end])
```

| Node | Module | Does |
|---|---|---|
| route | `agents/router.py` | Deterministic intent, refusals, IDs; model classifier only when no rule matches |
| query | `agents/query_agent.py` | Chooses MCP tools, typed evidence, signal check, charts, follow-up fetches |
| context | `agents/context_agent.py` | Hybrid retrieval (480-token section index), drops instructions, optional model screen, targeted second search |
| recommend | `agents/recommendation_agent.py` | Judges actions through `evaluate_action`, compares, requests what is missing |
| answer, validate | `agents/workflow.py`, `validator.py`, `entailment.py` | Model selects facts and quotes; code checks every line |
| (assembly) | `agents/compose.py` | Writes figures, actions, approvals, limitations; final consistency checks |

## 3. Shared state (`agents/state.py`)

`investigation_id, question, scope (with as_of_date), intent, route, abstain_reason` | query: `results, evidence, subjects, charts, sufficient, tool_name, signal, unavailable, limitations` | context: `index_id, passages` | recommendation: `decisions, chosen, policy_evidence, requests` | control: `answer, citations, mode, attempt, failures, passed, outage, tokens_used, trace`. The deadline, cancel event, model adapter and advisor are bound to the graph, not stored in state.

## 4. Routing

Simple and comparative metrics, forecasts, trade, growth, scenarios, pipeline, territory comparison and recorded outcomes are answered by the query agent alone. Document questions use the context agent alone. Why, what-should-we-do and feasibility questions use all three. A question ending "and what did AGCO report ..." runs query and context side by side. Refused: approvals and execution, SQL/files/credentials, prompt overrides, causal proof, dates after the cutoff, financing terms, discount shares, margin and profit, backtests, calendar quarters, off-topic. A dealer question with no dealer asks which one.

## 5. Models and budgets

| Setting | Agent and use | Default |
|---|---|---|
| `AGRIINTEL_MODEL_QUERY` | intent classifier; data-question fact selection | `GEMINI_MODEL`, else `gemini-3.1-flash-lite` |
| `AGRIINTEL_MODEL_CONTEXT` | relevance screen; document answers | same |
| `AGRIINTEL_MODEL_RECOMMENDATION` | investigation fact selection | same |
| `AGRIINTEL_TOKEN_BUDGET` | per investigation; no further model call once spent | 60000 |

All live runs so far used one model for every agent. Limits: run 75 s, generation 45 s, classifier 8 s, screen 10 s, MCP tool timeout in `mcp_server/client.py`; output capped (2048 generation, 64 classifier, 256 screen). Without a key, or on failure, the deterministic report is returned. Tables, commercial tools and feasibility questions call no generator.

## 6. Tools, actions, capability areas

**MCP tools (15):** `get_sales_metrics, get_dealer_performance, get_inventory_health, predict_dealer_risk, explain_prediction, rank_risks, search_knowledge, evaluate_action, forecast_demand, compare_dealers, simulate_scenario, find_trade_candidates, find_growth_opportunities, query_metrics, get_action_outcomes`. The last seven are in `mcp_server/commercial_tools.py`; the commercial ones need the reviewed v2 runtime.

**Actions:** ACT-01 transfer, 02 allocation, 03 performance review, 04 incentive, 05 financing, 06 replacement, 07 PTx upgrade, 08 winback, 09 aftermarket, 10 target review. Only ACT-03 and ACT-10 (monitor) can be `verified`; the rest stay `conditional` (named consent or data is missing), `infeasible` or `not checked`. Nothing is executed.

| Capability | How it is answered | Limit |
|---|---|---|
| Dealer sales risk | risk models, SHAP, investigation | provisional forecasts |
| Demand forecasting | `forecast_demand` | territory and family only |
| Inventory optimisation | inventory health, trade candidates, allocation flags | costs and distances assumed |
| Replacement | scored review list | rows outside training conditions are not shown as scores |
| Precision technology | compatibility rule | no likelihood |
| Parts and service | review list | no service revenue metric |
| Reactivation | inactive customer list | review only |
| Geographic | territory attainment, territory demand | no map, no dealer distance data |
| Market intelligence | dated public documents | quotes, no synthesis |
| Competitor intelligence | Deere and CNH filings | no competitor dealer data |
| Pricing and financing | scenario tool | assumed elasticities; financing terms and discount shares refused |
| Next best action | recommendation agent | conditional until approvals exist |

## 7. Response, progress and trace contracts

- `InvestigationResult` (unchanged type): see [AGENT_CONTRACT.md](../rag/AGENT_CONTRACT.md). New `results` keys: `territory_attainment, action_assessment, shortfall_bridge, growth_usable, outcome_before_after`.
- `action_assessment` columns: `action_id, feasibility, relevance, projected_exposure_usd, supported_potential_usd, unresolved_approvals, owner_role`. Exposure is the dealer's projected shortfall, not money an action recovers.
- Progress: `on_progress(stage, detail)` with stages `route, query_agent, context_agent, recommendation_agent, answer, validate, done`.
- Cancel: pass `cancel=threading.Event()`; setting it returns `NOT ANSWERED` within about 0.1 s.
- Trace: `result.trace` holds tool calls, `graph.node` events (node, agent, consumed and produced evidence IDs), model calls with tokens. `agents.trace.summarize(result)` gives `InvestigationTrace` (investigation ID, agents, order, transitions, tools, evidence, models, tokens, latency, validation, retries, abstention reason). With `AGRIINTEL_TRACE_DIR`, one JSON per request including that summary: persist that. No model reasoning is stored.

## 8. Product-owned integration requirements

1. Decision store must refuse approval, assignment and completion while approvals are open (handoff section 1).
2. Render `heatmap` (x, series, y), `funnel` (stage, value), `waterfall` (component, amounts) and `before_after` (phase, value) with `ui/charts_extra.py`; `ui.charts.render` currently draws them as bars.
3. The answer is plain text with line breaks and headings. `st.markdown` merges single lines and reads `$...$` as maths: preserve breaks and escape `$`.
4. Pass `cancel` and keep the adapter timeout above 75 s, or pass `deadline_s`.
5. Show `action_assessment` as the alternatives table and `validation.failures` when withheld.

## 9. Run

```bash
export AGRIINTEL_RUNTIME=../AgriIntel-Approved-Runtime AGRIINTEL_DATA_ROOT=<private v2 root>
.venv/bin/python -m evaluation.demo_journeys --offline      # ten journeys, no model calls
.venv/bin/python -m evaluation.demo_journeys                # live, paid
.venv/bin/python -m evaluation.run_benchmark --set 50 --limit 3 --offline
.venv/bin/python -m pytest tests -q                         # with AGRIINTEL_V2_RUNTIME and AGRIINTEL_V2_ROOT for v2 tests
.venv/bin/streamlit run app.py                              # product UI; not verified against this branch
```

## 10. Demonstration questions

The ten in `evaluation/demo_journeys.py`; recorded answers, paths and tokens are in `evaluation/results/demo_journeys_live.json` (two journeys were rerun after a fix and are marked). Also: "What should we do next for D0049?", "Which territories are furthest behind target?", "Is ACT-05 feasible for D0049?".

## 11. Remaining limitations

- Keyword routing: unfamiliar phrasing can still go to document search. The model classifier runs only when no rule matches.
- Fail-closed validation is not semantic entailment: a true paraphrase can be rejected, and then the verified tool output is shown as `NOT ANSWERED`.
- Excerpts in the deterministic report are the start of a passage and can be boilerplate. Conflicts between sources are not detected.
- Forecasts are provisional and over-predict in calibration; all commercial figures are synthetic.
- The single-agent baseline uses a fixed three-tool set: it shows what orchestration adds, not model quality.
