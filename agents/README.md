# agents/: Copilot entry point (C7)
`investigate(question, scope, incident_id=None) -> InvestigationResult` in `workflow.py`.

| File | Responsibility |
|---|---|
| `state.py` | `InvestigationState`, LangGraph's internal state |
| `router.py` | Keyword classifier and ID matching: a question about dealers or territories plus a metric word is `data` or `investigation`; everything else is `knowledge` |
| `llm.py` | Streaming Gemini answer generation (JSON schema: `answerable`, `answer`, `citations`). Model from `GEMINI_MODEL`; the code default `gemini-3.8-flash` was unavailable when tried, so set `gemini-3.1-flash-lite` |
| `validator.py` | Deterministic checks: citations were retrieved or computed; numbers trace to cited text or values, the question or playbook reasons. Dates are not checked |
| `playbook.py` | ACT-03 and ACT-10 feasibility from observed attainment and the model forecast (synthetic sample policy) |
| `workflow.py` | Graph `route -> query -> context -> recommend -> answer -> validate -> finalize`, at most 2 regenerations; all tool calls go through the MCP client |

**Routes:** `knowledge`, `data`, `investigation`, `abstain`. Three agents: Query & Analytics, Context & Research, Commercial Recommendation (graph nodes; only the answer node calls a model).

**Modes:** `llm` only when a model answer passed validation; otherwise a labelled `deterministic_fallback` evidence report. **Known defect:** `InvestigationResult.validation` reads `passed=True` even after a failed validation.

**Assumption:** public evidence uses `data_build_id = "index:<index_id>"` until the lead rules on typed provenance.

**Verify:** `.venv/bin/python -m pytest tests/agents -q` (19 tests). Full state: [handover](../docs/handover/RAG_MCP_AGENTS_HANDOVER.md).
