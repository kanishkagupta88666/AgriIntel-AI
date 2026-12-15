# mcp_server/: MCP tools over stdio (C5)
| File | Responsibility |
|---|---|
| `server.py` | FastMCP server `agriintel`. Tools: `search_knowledge`, `get_sales_metrics`, `get_dealer_performance`, `get_inventory_health`, `evaluate_action`. Metric tools wrap `services/metrics.py`; `evaluate_action` wraps `agents/playbook.py`. Every metric tool accepts `expected_build_id` and fails with `snapshot_changed` if the published build differs |
| `client.py` | `Connection` (one server process, lazy start, restart on death, tool errors never retried), `ToolSession` (per-investigation trace and build pinning), `ToolService` (shared connection on a background loop for synchronous callers), `get_service()` / `shutdown_service()` |

**Not registered, deliberately:** `predict_dealer_risk`, `explain_prediction`, `rank_risks` (Agent 1's models do not exist yet) and `forecast_demand`, `compare_dealers`, `find_trade_candidates`, `simulate_scenario`. A test pins the registered list.

**Verify:** `.venv/bin/python -m pytest tests/mcp_server -q` (22 tests, about 75 s: starts real server processes). Latency: `python -m evaluation.mcp_latency`, `python -m evaluation.workflow_perf`.
