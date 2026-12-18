# Session report: retrieval, MCP and LangGraph interfaces (Agent 2, tasks 1 to 3)
- **Session ID / date:** agent2-rag, 2026-12-15 (UTC). **Agent:** Agent 2, Sonnet 5.5. **Branch:** `feat/agentic-rag`, baseline `5e8cf57`.
- **Objective:** tasks 1 to 3 of the Agent 2 brief in `docs/project/plans/2026-12-13_parallel-launch.md`.

## Implementation changes
| Task | Commit | Result |
|---|---|---|
| 1 Retrieval | `87d6965` | `rag/`: chunking, BGE index, BM25, rank fusion, filters before ranking |
| 2 Evaluation | `aa7bdc4` | `evaluation/retrieval_eval.py`, 32 questions, [results](../rag/RETRIEVAL_EVALUATION.md) |
| 3 MCP and workflow | this commit | `mcp_server/`, `agents/`, latency measurements |

## Files and folder responsibilities
`rag/` retrieval; `mcp_server/` stdio server and protocol client; `agents/` state, router, validator, Gemini wrapper, graph; `evaluation/` question set, harnesses and committed raw results; `tests/rag`, `tests/mcp_server`, `tests/agents`. Each of the first three has a README. Docs: `docs/rag/RETRIEVAL_EVALUATION.md`, `docs/rag/LATENCY_AND_MCP.md`.

## Design decisions
- Filters before ranking (C6), including BM25 statistics, so a late document can't influence IDF. Dense search is exact NumPy: FAISS is not in `requirements.lock`.
- Abstention is the answering model's decision (`answerable=false`), not a retrieval-score cut-off: scores overlap (retrieval evaluation).
- Routes needing metrics abstain with a stated reason; no stand-in tools. A test asserts the tool list is exactly `["search_knowledge"]`.
- API keys are not passed to the server process. Gemini errors record code and status only.
- Assumption for the lead: knowledge evidence carries `data_build_id="index:<index_id>"` (public documents have no warehouse build).

## Data and partition changes
Published index `idx_d0a3b968a3e3` under `$AGRIINTEL_DATA_ROOT/index/` (git-ignored): 1,190 chunks, 21 documents, 384 dimensions, 2,762,673 bytes, built in 41.9 s, peak RSS about 570 MB. Source kind: public. Pointer: `index/current.json`. Not a Bronze/Silver/Gold table and not an ML split.

## Insights (labelled; lead to copy into the register)
| # | Finding | Evidence, period, source | Limitation |
|---|---|---|---|
| 1 | Hybrid retrieval beats either method alone: Recall@5 0.88, MRR 0.793 vs BM25 0.80 / 0.760 and vector 0.72 / 0.583 | 25 answerable questions, 2026-12-15, public documents | Small, implementer-written set; 2-question gap to BM25 isn't significant |
| 2 | Retrieval scores can't detect unanswerable questions: top cosine 0.684 to 0.880 (answerable) vs 0.575 to 0.785 (not) | 32 questions, same run | 7 unanswerable cases |
| 3 | MCP start-up (about 3.7 s) dwarfs tool time (median 13 ms; about 1.6 ms protocol overhead) | `mcp_latency.json`, 1 start-up sample | Single machine |
| 4 | `gemini-3.8-flash` failed on every call (503, 504); `gemini-3.6-flash` worked but with 7.6 to 37.5 s latency, so live answers can't meet an interactive budget without streaming or a faster model | `llm_latency.jsonl`, 12 + 2 calls, 2026-12-15 | One day, possibly an incident; not a benchmark |
| 5 | Persistent retrieval misses are ranking problems (right chunk exists): "fastest region", employee count, Panorama intro | `retrieval_idx_d0a3b968a3e3.json` | A reranker is untested |

## Commands and actual results
- `.venv/bin/python -m rag.build`: 1,190 chunks, 41.9 s.
- `.venv/bin/python -m evaluation.retrieval_eval`: table above; 0 late documents returned.
- `.venv/bin/python -m evaluation.mcp_latency`, `evaluation.llm_latency` (3 processes): see `docs/rag/LATENCY_AND_MCP.md`.
- `.venv/bin/python -m pytest tests -q -rxs`: 181 passed, 1 xfailed (known C0.2 defect, marker untouched), 63 s. `uv pip check`: compatible.
- Live check through `investigate()` with `GEMINI_MODEL=gemini-3.6-flash`: one answered and validated question, one model abstention.
- Gate section C (secret scan, tracked-file scan, shared config diff): staged-diff secret patterns, tracked secret-type files: nothing found. `.gitignore` differs from `origin/main` only because main has since changed it (this branch does not touch it): the lead propagates it.
- `scripts/gemini_smoke.py` (default model): exit 1, 503 UNAVAILABLE, 3 of 3 runs.

## README updates
Status rows for retrieval, MCP/LangGraph and live LLM; `rag/`, `mcp_server/`, `agents/` READMEs; RAG_DESIGN status and deviations.

## Limitations and blockers
- **Blocker:** `gemini-3.8-flash` unavailable today; no 3.8 versus Flash-Lite comparison possible. Lead decides the demo model.
- `investigate()` starts a new server each call (about 3 to 4.7 s); a shared session is the first task 5 speed-up.
- Not built: metric tools (waiting for `services/`), `evaluate_action`, the three-agent split, charts, playbook.
- 8 of 21 documents are undated; retrieval flags them but the answering prompt only warns the model, and the validator doesn't check time claims.
- `agents/` router is keyword-based and will misroute some questions.

## Next steps
Task 4 once Agent 1 publishes `services/metrics.py`; share one MCP session; try a reranker for the three persistent misses; retry `gemini-3.8-flash`.
