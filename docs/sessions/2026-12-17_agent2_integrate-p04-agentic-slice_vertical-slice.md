# P0.4 agentic vertical slice

**Session** 2026-12-17 · Claude Code (RAG workstream) · `integrate/p04-agentic-slice`

**In plain English:** the Copilot can now investigate the riskiest dealer on the approved v2 data through real MCP calls, check its own figures, and abstain when the check fails. It matters because the answer can be traced to evidence and is never shown as successful when validation failed.

## Objective and result
Resume the RAG work, fix R-19 and R-17, evaluate retrieval, and build the v2 investigation. Stopped at the P0.4 checkpoint. **Not independently verified.**

## Changes
| Area | Change |
|---|---|
| Branch | Product `2fd1a3e` merged into the RAG line (one README conflict, both sides' rows kept) |
| `mcp_server/` | `client.py`: single restart, one retry, 30 s timeout. `server.py`: caps. New `runtime.py`, `v2_root.py` |
| `agents/` | Investigation flow with signal check and SHAP chart; `check_claims`, `check_structure`; failed validation abstains; fixed synthetic and policy labels; default model Flash-Lite |
| `rag/` | Section-aware chunking, now the index default |
| `evaluation/`, `tests/` | `retrieval_compare`, `citation_support`, `v2_investigation`; new reliability, validation, v2 protocol and chunking tests |

## Design decisions
- v2 services exist only at `5972952`. The MCP server imports them from that checkout after verifying it (the product's own check), instead of merging divergent service code. Contracts used by the caller are identical.
- A private, git-ignored data root: warehouse linked read-only, models, marts and pointer copied. No shared pointer, dataset, model or production artifact was changed.
- Assumption: the playbook's 0.5 risk trigger and 90% attainment threshold are unchanged; the v2 model's own threshold is 0.4779.

## Data and partitions
No dataset generated, retrained, published or activated. New local artifact: retrieval index `idx_d09a91205477`, 2,635 chunks, 384 dimensions, 5,706,543 bytes, 69 s, peak RSS 640 MB. No train/validation/test split was touched.

## Measured results
| Check | Result |
|---|---|
| `pytest tests` | 473 passed, 15 skipped (13 need Playwright, 2 are v2 tests) |
| `test_v2_runtime.py` with v2 variables | 2 passed: MCP ranking equals the direct service; unapproved checkout refused |
| `uv pip check` | 140 packages compatible |
| R-19 reproduction before the fix | 5 of 6 concurrent calls failed, 6 restarts |
| Live v2 investigation, final code | 5/5 passed on attempt 1; wall 3.1 to 10.6 s, median 7.3 s; 5,315 tokens in, 392 out; $0.0019 each; 0 API retries |
| Independent SQL | D0015 retail USD 8,184,970.99 and target USD 11,754,562.61 match the tool |
| Retrieval, citation support | [Evaluation](../rag/RETRIEVAL_EVALUATION.md) |

## The investigation and its trace
Question: "Which dealer has the highest financial risk of missing target, why, and what should management do?" Knowledge date 2026-10-31. Full result: `evaluation/results/v2_investigation_gemini-3.1-flash-lite.json`.

| Step (MCP call unless marked) | Time |
|---|---:|
| router (local) | 0 ms |
| `rank_risks` | 28 ms |
| `get_dealer_performance` | 14 ms |
| `get_inventory_health` | 12 ms |
| `predict_dealer_risk` | 15 ms |
| `explain_prediction` | 7 ms |
| signal check (local): corroborated, attainment 0.6963 | 0 ms |
| `search_knowledge` | 34 ms |
| `evaluate_action` ACT-03, ACT-10 | 25 and 24 ms |
| Gemini (local) | 2.9 s |
| validator (local): passed | 2 ms |

Outcome: ACT-03 `verified`, ACT-10 `conditional` on `sales_finance_target_approval`; charts from `rank_risks` and `explain_prediction`. Top attributions (log-odds): next-quarter target +7.91, pipeline value -2.66, pipeline due -1.79, large size band +1.52, six-month revenue +1.35.

## Failures and tradeoffs found on the way
- The first live answer omitted the "why"; a cited attribution is now required.
- One validated answer called the forecast gap "observed"; a prompt rule was added. The validator cannot detect this.
- Quoting a negative contribution by its size failed validation twice per run until the validator was fixed.
- GPU memory ran out while other processes held it; the comparison ran on CPU.

## Known limitations and open decisions
- The generated answer does not use the retrieved public passages, although they are returned; the retrieval query is generic market terms plus the question, and older filings can outrank current ones.
- Validation checks figures, IDs, units, dates and labels, not meaning. Month names are not checked.
- Development question sets only; the independent 50 and 136 questions were not used.
- Missing tools, 8 playbook actions, benchmarks, external client, injection tests, persistence: see [traceability](../architecture/TRACEABILITY.md).
- Worst-case run time exceeds the product's 90 s Copilot timeout.
- Decisions for the owner: accept strict undated handling (amend C6); who writes the independent retrieval labels; whether the 0.5 playbook trigger should follow the model threshold.
- `docs/project/PROGRESS.md` and `CHANGELOG.md` were not edited (lead-owned).

## Remaining for independent verification
Rerun the suite and v2 tests from a clean checkout; verify figures with your own SQL; review live answers for unsupported wording; score retrieval on independently written questions; kill the MCP server during concurrent use; confirm that shared pointers are unchanged.

## Next
Stop at this gate. After verification: remaining tools, then benchmarks.
