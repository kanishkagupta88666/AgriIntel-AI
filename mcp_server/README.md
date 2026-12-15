# mcp_server/: MCP tools over stdio (C5)
| File | Responsibility |
|---|---|
| `server.py` | FastMCP server `agriintel`, stdio. Registers **one** tool: `search_knowledge(query, knowledge_as_of, categories?, k=5)`. Loads the index named by `AGRIINTEL_INDEX_ID` or `index/current.json` at start-up and fails there if none is published |
| `client.py` | `ToolSession`: starts the server as a separate process and calls tools through the protocol. Records a `TraceEvent` (tool, sanitised arguments, duration, error) per call. Passes only `PATH`, `HOME`, `AGRIINTEL_*` and `HF_HUB_OFFLINE` to the server: API keys never reach it |

**Not registered, deliberately:** `get_sales_metrics`, `get_dealer_performance`, `get_inventory_health`, `predict_dealer_risk`, `explain_prediction` (wait for Agent 1's `services/`) and `evaluate_action` (task 4). No stand-ins exist, and a test asserts the tool list is exactly `["search_knowledge"]`.

**Verify:** `.venv/bin/python -m pytest tests/mcp_server -q` (starts a real server process; about 20 s because BGE loads). Latency: `.venv/bin/python -m evaluation.mcp_latency`.
