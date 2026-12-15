# agents/: Copilot entry point (C7)
`investigate(question, scope, incident_id=None) -> InvestigationResult` in `workflow.py`.

| File | Responsibility |
|---|---|
| `state.py` | `InvestigationState`, LangGraph's internal state |
| `router.py` | Deterministic first-slice classifier: a question about dealers or territories plus a metric word is `data` or `investigation`; everything else is `knowledge` |
| `llm.py` | Gemini answer generation (JSON schema: `answerable`, `answer`, `citations`). Model from `GEMINI_MODEL`, default `gemini-3.8-flash`. Errors report code and status only |
| `validator.py` | Deterministic checks: each citation is a retrieved chunk, each number appears in a cited passage or in the question |
| `workflow.py` | Graph `route -> retrieve -> answer -> validate -> (answer again, at most 2 retries) -> finalize`; retrieval goes through the MCP client |

**Routes built:** `knowledge` and `abstain`. `data` and `investigation` abstain with a stated reason because no metric service exists. **Not built:** the three-agent split, metric tools, the playbook and charts (tasks 4 and 5).

**Modes:** `llm` only when Gemini wrote an answer that passed validation. No key, an API failure or three failed validations give `deterministic_fallback`: the top three retrieved passages, labelled as such. A model decision that the passages can't answer gives route `abstain`. Retrieval scores are not used to abstain because they can't separate unanswerable questions ([evaluation](../docs/rag/RETRIEVAL_EVALUATION.md)).

**Assumption:** knowledge evidence uses `data_build_id = "index:<index_id>"`, because public documents have no warehouse build. Lead to confirm.

**Verify:** `.venv/bin/python -m pytest tests/agents -q`.
