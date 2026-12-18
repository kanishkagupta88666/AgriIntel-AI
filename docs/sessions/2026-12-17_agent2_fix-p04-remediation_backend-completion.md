# Session report: P0.4 remediation and backend completion

- **Session / date:** `ec158f15`, 2026-12-17
- **Agent / branch:** Agent 2 (RAG, MCP, LangGraph), `fix/p04-remediation` from 71cc7ad
- **Objective:** close the independent HOLD findings of `8cffb72` in this scope and complete the remaining backend. Not independently verified; no production claim.

## Implementation
- Fail-closed sentence support (`agents/entailment.py`); ACT-03 prerequisite; routing, refusals, dealer/territory containment, 75 s deadline, trace files.
- The model selects fact IDs and quotes documents; code writes figures, actions and approval states.
- Seven more MCP tools (15 total), ten playbook actions, commercial routes and chart specs.
- Token-bounded ingestion and index verification; judge adapter, single-agent baseline, demo journeys.

## Folders and files
- `agents/`: orchestration and checks. `mcp_server/`: tools. `rag/`: corpus, chunks, index, search. `evaluation/`: ablation, judge, baseline, journeys and results. Component notes are in each README.

## Design decisions
- Fail closed: a rejected true paraphrase is preferred to an accepted unsupported claim.
- Only ACT-03 and ACT-10 can be `verified`; the other eight stay conditional because consent, eligibility and budget data are not held.
- Keyword router instead of a model planner: deterministic and testable, with limited phrasing coverage.

## Data and partitions
- No dataset, model, mart or shared pointer change. Index built in private roots only: `idx_43f1ae99b483`, 27 documents, 3,411 chunks, 7.0 MB, build about 190 s. Shared pointer hashes unchanged.

## Insights
- RAG-07 to RAG-09 in `docs/project/INSIGHTS_REGISTER.md` (development questions and SYNTHETIC data; none is a benchmark).
- D0015, forecast 2026-11-01 to 2027-01-31 (SYNTHETIC, provisional): miss risk 99%, projected shortfall USD 3,899,109; observed Aug to Oct attainment 69.6% agrees. A review candidate, not a cause.

## Commands and results
- `pytest tests` with private roots and v2 runtime: **516 passed, 13 skipped, 1 xfailed, 99 subtests**. Skips: Playwright not installed. xfail: decision store prerequisites (Product).
- `uv pip check`: 140 packages compatible.
- `python -m evaluation.chunk_ablation`: table in `docs/rag/RETRIEVAL_EVALUATION.md`.
- `python -m evaluation.demo_journeys`: eight journeys ran; the three generated ones passed validation with `gemini-3.1-flash-lite`. Cost was not computed.
- Published safety harness replay (cases already read): claims 27/28, actions 10/10, conditional decision still completes.
- Test expectations changed with the contract: unknown dealer is a bounded refusal; two validation fixtures use checkable sentences; "priority risk" for the priority ranking; ten evaluated actions; 15 server tools; five former refusals now answered by tools.

## README updates
Status rows, agent implementation status, component READMEs, contract, traceability, handover.

## Limitations and blockers
- Not semantic entailment; answers read as lists. Table and page-span fidelity unverified. No caller cancellation.
- No human-labelled judge pairs, 50/136-question run or external MCP client check. Frontend tests, browser tests and ruff not run.
- Product: decision store, browser tests (`docs/handover/P04_PRODUCT_HANDOFF.md`).

## Next steps
Independent retest per `docs/rag/P04_REMEDIATION_STATUS.md`; Product fixes; new blind retrieval set.
