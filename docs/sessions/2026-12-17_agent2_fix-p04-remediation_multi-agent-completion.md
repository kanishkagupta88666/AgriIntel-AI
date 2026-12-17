# Session report: multi-agent intelligence backend completion

- **Session / date:** `ec158f15`, 2026-12-17
- **Agent / branch:** Agent 2, `fix/p04-remediation` from 5d5ea5a
- **Objective:** finish multi-agent orchestration, routing, model configuration, visualisation, traces, evaluation runner and demonstrations, and hand over to Codex. No retrieval ablation, data, model, activation or React change.

## Implementation and files
`agents/`: graph split into `query_agent`, `context_agent`, `recommendation_agent`, `compose`, `charts`, `models`, `trace`; router extended (feasibility, territory, pipeline, clarification, side-by-side context, model fallback). `mcp_server/`: per-agent session views; `query_metrics` serves open opportunities. `evaluation/`: ten journeys, `run_benchmark.py`.

## Design decisions
Feedback is one round each way. Actions are all judged for an investigation and only the named ones for a feasibility question; relevance orders them. Model calls only where selection, quoting, screening or labelling is needed. Contract types are unchanged; the trace summary is an agents-owned model.

## Data and partitions
No change. Private roots only.

## Insights
RAG-10 in the register. Demonstration figures are SYNTHETIC and provisional.

## Commands and results
- `python -m evaluation.demo_journeys` (live, `gemini-3.1-flash-lite`): first pass seven of ten passed as intended; two routing faults fixed and those two rerun (both pass); refusal journey declined as intended.
- `python -m evaluation.run_benchmark --set 136 --only SAL-02 SAL-08 DLR-01 --offline`: runner smoke only, not a benchmark.
- Full suite (private roots and v2 runtime): 538 passed, 13 skipped, 1 xfailed, 99 subtests passed in 198.72s (0:03:18). Skips are browser tests (Playwright not installed) ; xfail is the Product store defect. Two journey chart counts were updated because investigations and trade lists now draw more charts.
- `uv pip check`: compatible. Shared pointer hashes unchanged.

## README updates
Status row, agent status, component README, contract, traceability, insights, progress (on this branch at the owner's request).

## Limitations, blockers, next steps
See [the backend handover](../handover/INTELLIGENCE_BACKEND_HANDOVER.md). Next: Codex integration, Product fixes, independent retest.
