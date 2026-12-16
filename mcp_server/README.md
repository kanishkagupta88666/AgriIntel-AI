# mcp_server/: MCP tools over stdio (C5)
| File | Responsibility |
|---|---|
| `server.py` | FastMCP server `agriintel`. Tools: `search_knowledge`, `get_sales_metrics`, `get_dealer_performance`, `get_inventory_health`, `predict_dealer_risk`, `rank_risks`, `explain_prediction`, `evaluate_action`. Metric and model tools wrap `services/metrics.py`; `evaluate_action` wraps `agents/playbook.py`. Snapshot tools fail with `snapshot_changed` if the published build differs from `expected_build_id` |
| `client.py` | `Connection` (one server process, lazy start, restart on death, tool errors never retried), `ToolSession` (per-investigation trace and build pinning), `ToolService` (shared connection on a background loop for synchronous callers), `get_service()` / `shutdown_service()` |

**Not registered:** `forecast_demand`, `compare_dealers`, `find_trade_candidates`, `simulate_scenario` (their services are on an unmerged, unapproved branch) and the ADR 0004 tools `query_metrics`, `find_growth_opportunities`, `get_action_outcomes`. A test pins the registered list.

**Known gaps:** no client call timeout; `k` and `limit` are not capped; one concurrency test failed once (`Connection closed`), cause not established.

**Verify:** `.venv/bin/python -m pytest tests/mcp_server -q` (29 tests; starts real server processes). Latency: `python -m evaluation.mcp_latency`, `python -m evaluation.workflow_perf`. Full state: [handover](../docs/handover/RAG_MCP_AGENTS_HANDOVER.md).
