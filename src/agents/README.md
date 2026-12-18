# agents/: Copilot entry point (C7)
`investigate(question, scope, incident_id=None) -> InvestigationResult` in `workflow.py`.

| File | Responsibility |
|---|---|
| `state.py` | `InvestigationState`, LangGraph's internal state |
| `router.py` | Keyword classifier and ID matching: a question about dealers or territories plus a metric word is `data` or `investigation`; everything else is `knowledge` |
| `llm.py` | Streaming Gemini answer generation (JSON schema). Model from `GEMINI_MODEL`, default `gemini-3.1-flash-lite`; records model version, tokens, retries, timeouts |
| `validator.py` | `validate_answer`: citations exist; numbers trace. `check_claims`: money and percent units, dates and years, forecast and attribution wording, a cited attribution for "why", open approvals. `check_structure`: charts match results, one data build, no late passage. **Meaning is not checked** |
| `playbook.py` | ACT-03 and ACT-10 feasibility from observed attainment and the model forecast (synthetic sample policy) |
| `workflow.py` | Graph `route -> query -> context -> recommend -> answer -> validate -> finalize`, at most 2 regenerations; all tool calls go through MCP. An investigation ranks (or takes the named dealer), reads observed sales and stock, forecast and SHAP, and checks the forecast against observed attainment |

**Routes:** `knowledge`, `data`, `investigation`, `abstain`. Three agents: Query & Analytics, Context & Research, Commercial Recommendation (graph nodes; only the answer node calls a model).

**Modes:** `llm` only when a model answer passed validation; otherwise a labelled `deterministic_fallback` report. A failed validation or consistency check returns `route="abstain"` with `validation.passed=False`. Contract for callers: [AGENT_CONTRACT.md](../../docs/rag/AGENT_CONTRACT.md).

**Assumption:** public evidence uses `data_build_id = "index:<index_id>"` until the lead rules on typed provenance.

**Verify:** `.venv/bin/python -m pytest tests/agents -q` (includes `test_validation.py`). Full state: [handover](../../docs/handover/RAG_MCP_AGENTS_HANDOVER.md).

## P0.4 remediation

- `entailment.py`: fail-closed sentence support and the canonical wording of each evidence record.
- `router.py`: refusals, commercial tool intents and argument parsing (deterministic; unmatched phrasings fall to document search).
- `playbook.py`: ACT-01 to ACT-10. Only ACT-03 and ACT-10 (monitor) can be `verified`.
- Verify: `tests/agents/` (`test_guardrails.py`, `test_containment.py` hold the failure-class regressions).

## Modules after backend completion

`workflow.py` (graph), `query_agent.py`, `context_agent.py`, `recommendation_agent.py`, `compose.py` (answer assembly), `charts.py`, `models.py` (per-agent models and budget), `trace.py`, `state.py`. See [the backend handover](../../docs/handover/INTELLIGENCE_BACKEND_HANDOVER.md).
