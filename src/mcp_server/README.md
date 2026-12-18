# mcp_server/: MCP tools over stdio (C5)
| File | Responsibility |
|---|---|
| `server.py` | FastMCP server `agriintel`. Tools: `search_knowledge`, `get_sales_metrics`, `get_dealer_performance`, `get_inventory_health`, `predict_dealer_risk`, `rank_risks`, `explain_prediction`, `evaluate_action`. Metric and model tools wrap `services/metrics.py`; `evaluate_action` wraps `agents/playbook.py`. Snapshot tools fail with `snapshot_changed` if the published build differs from `expected_build_id` |
| `client.py` | `Connection` (one server process, lazy start; a 30 s timeout per call, not retried; a broken connection is replaced once however many callers saw it, then retried once, then `TransportError`; tool errors never retried), `ToolSession` (trace and build pinning), `ToolService` for synchronous callers |
| `runtime.py` | With `AGRIINTEL_RUNTIME`, verifies the reviewed v2 checkout and sealed artifacts (the product's `frontend.preview.validate`) and imports services from it |
| `v2_root.py` | Builds the isolated, git-ignored v2 data root under `logs/` |

**Limits:** `k` 1 to 20, `limit` 1 to 50, `top` 1 to 20, query up to 2,000 characters, 2,000 result rows. Out-of-range requests are refused, never truncated.

**Not registered:** `forecast_demand`, `compare_dealers`, `find_trade_candidates`, `simulate_scenario` (their services exist in the approved v2 runtime and are not wrapped yet) and the ADR 0004 tools `query_metrics`, `find_growth_opportunities`, `get_action_outcomes`. A test pins the registered list.

**Known gaps:** the event that first broke the connection in the one historical concurrency failure was never observed; external client interoperability is untested; no authentication (local stdio only).

**Verify:** `.venv/bin/python -m pytest tests/mcp_server -q` (starts real server processes; `test_v2_runtime.py` needs `AGRIINTEL_V2_RUNTIME` and `AGRIINTEL_V2_ROOT`). Latency: `PYTHONPATH=src python -m evaluation.mcp_latency`, `PYTHONPATH=src python -m evaluation.workflow_perf`. Full state: [handover](../../docs/handover/RAG_MCP_AGENTS_HANDOVER.md).

## Commercial tools (P0.4 remediation)

`commercial_tools.py` holds thin compositions for `forecast_demand`, `compare_dealers`, `simulate_scenario`, `find_trade_candidates`, `find_growth_opportunities`, `query_metrics` and `get_action_outcomes`. The first five need `AGRIINTEL_RUNTIME` and its published models and refuse without them. `query_metrics` serves retail and wholesale revenue, attainment, inventory, aged inventory and CRM conversion; customer and service revenue are not served. `get_action_outcomes` reads the decision store read-only. Verify: `tests/mcp_server/test_commercial_tools.py` with `AGRIINTEL_V2_RUNTIME` and `AGRIINTEL_V2_ROOT`.
