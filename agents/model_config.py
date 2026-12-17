"""Every model choice and limit in one place. Data only, so a model can be changed without touching the workflow.

The environment may override a name (AGRIINTEL_MODEL_QUERY, _CONTEXT, _RECOMMENDATION, _FALLBACK, GEMINI_MODEL) and may
narrow the free list (AGRIINTEL_MODEL_ALLOWLIST). It can never add a model that is not in FREE_MODELS: that takes a
reviewed change here, with evidence. A name outside the list is not called; the deterministic answer is used.
"""
# Owner-authorised for the free tier of the Gemini Developer API. Pro models and gemini-4-* are paid: never list them.
FREE_MODELS = {
    "gemini-3.1-flash-lite": "pricing page, Standard free tier, input and output free of charge (lead, 2026-12-18)",
    "gemini-3.6-flash": "pricing page, Standard free tier, input and output free of charge (lead, 2026-12-18)",
    "gemini-3.8-flash": "pricing page, Standard free tier, input and output free of charge (lead, 2026-12-18)",
}
AGENT_MODELS = {"query_analytics": "gemini-3.1-flash-lite", "context_research": "gemini-3.1-flash-lite",
                "commercial_recommendation": "gemini-3.1-flash-lite"}
ALTERNATE = "gemini-3.6-flash"  # the only other model tried when the first is unavailable or rate limited
REST_AFTER_429_S = 60.0         # a rate-limited model is not called again before this

# Tokens. `investigation` covers input plus output over all calls. The rest bound one call: `input` is everything
# sent, and `evidence`, `notes` and `passages` are the most each may take of it. Notes (limitations) go in first.
BUDGETS = {"investigation": 60_000, "input": 12_000, "evidence": 4_000, "notes": 1_500, "passages": 5_000,
           "handoff": 800, "generation": 2_048, "screen": 256, "classify": 64}
EVIDENCE_RECORDS = 60    # records one tool result may hand to the next step
MAX_TOOL_CALLS = 40      # per investigation; the longest journey uses fewer than 25
