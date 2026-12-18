# Chart-aware chat context, token budgets and gated Gemini · 18 December 2026

Agent: Claude (AI intelligence). Branches: `feat/final-ai` (adapter) and `feat/final-agents` (agents, final commit `1edd850`, pinned by `CHECKPOINT` in `frontend/agent_runtime.py`).

**Objective.** Answer questions from the chart the manager is looking at, keep follow-ups coherent, bound every model request, and prove the free Gemini path on a small live sample. All sales, stock and dealer figures are synthetic. Public documents are real.

## Changes

| Where | What |
|---|---|
| `frontend/context.py` | Server-issued conversation tokens; 200 conversations, 6 turns, 30 minutes. Turns hold identifiers only, so every figure is read again. Reference resolution, scope check, one short clarification, briefs, suggestions |
| `frontend/server.py` | `conversation`, `page`, `focus` inputs; `regions`, `outlook`, `history` when present; 413 and 429 errors; plain citations; a question naming an annual report, 10-Q or earnings release is never answered from another kind |
| `frontend/agent_runtime.py` | Exact clean agent pin; several allowlisted models checked at startup |
| `agents/model_config.py` | The single place for models, allowlist and token limits. The environment can narrow the list, never extend it |
| `agents/outbound.py` | Credentials, emails, phone and identity numbers are never sent; such questions are answered deterministically |
| `agents/context_budget.py` | Trims passages to whole sentences and drops the least relevant facts first |
| `agents/llm.py`, `models.py`, `workflow.py` | One alternate on 429 or unavailable, then deterministic. Trace records the model that answered, tokens, latency and cost |

## Design

- The dashboard's own rows answer chart questions. The agents handle causes, actions, documents and rankings beyond the chart.
- `brief` is built by code from typed results in both modes, number first. The generated text only selects evidence and is validated; it does not write figures into the brief.
- Limits per investigation: 60,000 tokens in total, 12,000 input, 4,000 facts, 5,000 passages, 1,500 notes, 800 handoff, 2,048 output, 40 tool calls, 25 graph steps.
- The token estimate was recalibrated after facts were underestimated live (3,500 against 4,444). Afterwards it was above the count in every checked request, for example 4,056 against 3,669.

## Results

| Check | Result |
|---|---|
| `tests/agents` at the final agent commit | 101 passed, 1 expected failure |
| `tests/agents`, `test_commercial_tools`, `test_v2_runtime` before recalibration | 110 passed, 1 expected failure |
| `frontend/test_context.py` and `test_product.py` | 50 passed, 7 skipped (they need a server), `test_browser` excluded because `playwright` is not installed |
| Seven scripted conversations, 48 turns, same assertions | All passed. Over HTTP on port 3102 at the first pin; in-process at the final pin |

Live sample, `gemini-3.1-flash-lite`, 18 generation requests in total, no 429 seen. All 7 final questions had mode `llm` and passed the validator.

| Question | Tokens in/out | Time, live | Time, deterministic |
|---|---|---|---|
| AGCO on dealer inventory | 2,795 / 126 | 7.1 s | 6.9 s (first call) |
| Deere annual report, tractor demand | 2,336 / 53 | 1.3 s | 0.1 s |
| Highest chance of missing target | 3,669 / 48 | 8.6 s (first call) | 0.2 s |
| Why is D0015 at risk | 7,755 / 409 | 8.3 s | 2.4 s |
| What action to consider | 7,930 / 278 | 5.6 s | 0.5 s |
| T04 largest shortfall | 3,365 / 132 | 9.9 s (first call) | 2.6 s |
| Why is D0111 at risk | 9,690 / 451 | 7.8 s | 2.3 s |

For the five data and investigation questions the brief and the recommendation were identical in both modes, so Gemini added time and no visible benefit. For the Deere question it found a supporting quote where the deterministic path says the documents do not state it. Flash-lite therefore stays on all three agents. `gemini-3.6-flash` is the only alternate and has been tested with fakes, not live. One earlier live question was cancelled by a server restart and is not counted as a result.

A pattern scan for Google key shapes found none in logs, traces, transcripts or source. The key file was not opened by hand.

Transcripts are local and ignored by Git: `logs/conversations/deterministic`, `logs/conversations/live`, `logs/conversations/deterministic-compare`.

## Tests changed because the agreed behaviour changed

`test_each_agent_has_its_own_model_setting` now uses allowlisted names. Provider tests pass the new `allowed` argument. The forecast test was ported to the new context interface. `evaluation/llm_benchmark.py` lost an argument that no longer exists.

## Limits

- No route for dealer margin or discount, dealer or yearly revenue forecast, stock trend or forecast, product-level dealer risk, PTx likelihood, competitor or market share. Outcomes are empty until one is recorded. These are answered with a plain statement of what is missing.
- `regions` and `outlook` were tested with invented rows only; the real figures are on the UI branch.
- Conversation state is in memory, for one process. A restart starts a new conversation.
- The lifecycle, reliability server and server process tests gave 12 file-not-found errors in this worktree before any change, apparently because it has no knowledge base. They were not rerun afterwards.

## Next

Point `sealed.py`, `deploy/integrated/prepare.py` and `scripts/demo` at agent commit `1edd850`; they still name the old checkout. Then repeat the seven conversations against the merged build, including `regions` and `outlook`.

## Commands

`pytest tests/agents` with `AGRIINTEL_DATA_ROOT` set; `pytest frontend/test_context.py frontend/test_product.py --deselect frontend/test_product.py::test_browser`; for the conversations, start the adapter and set `AGRIINTEL_CHAT_URL`.
