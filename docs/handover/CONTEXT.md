# Fresh-session brief · 16 December 2026

> **Historical record.** P0.3 was approved the same day, with limits, and the later phases were completed. Current state: [final handover](FINAL_PROJECT_HANDOVER.md).

AgriIntel AI is a local-first agricultural equipment decision-support prototype. The goal is to connect dealer risk, evidence, feasible options and human decisions to simulated outcomes. All enterprise records are synthetic. Public sources remain separate.

**Stop at P0.3.** Independent verification at `7721325` found two defects. Runtime correction `5972952` passed the original negative probe. Independent ML approval remains outstanding. No release, activation, merge, RAG or MCP work is authorized by this handover.

| Location | Responsibility |
|---|---|
| ~/Projects/AgriIntel-Data · feat/data-engineering | Generator, warehouse, marts, scoped metrics, models, commercial services, cache and tests |
| ~/Projects/AgriIntel-AI · integrate/verified-handover | Integration lead owns independent checks, gate decisions, shared ledger and release coordination |
| Agentic AI and product owners | Later retrieval, tools, orchestration, dashboards, decision store and feedback, subject to authorization |

**Exact state.** Active data is syn-interview-s42-v1a.2-00e438b8bd. The isolated warehouse is syn-interview-s42-v2.0-3a0ed2a85d. The model package is s42-v2-a3ef88e10f7e under AgriIntel-Data/data/models, authored at eb6af9f and anchored at d2067d1. Mart marts-3a0ed2a85d-3dbd6594 and policy applicability-envelope-3a0ed2a85d-896e547f72f0 are paired with it. [Exact predictor IDs and limitations](ML_ENGINEERING_HANDOVER.md) · [Data inventory](DATA_ENGINEERING_HANDOVER.md).

1. Read AGENTS.md, CLAUDE.md, README, docs/project/PROJECT_SPEC.md, docs/project/IMPLEMENTATION_PLAN.md, docs/architecture/ARCHITECTURE.md, docs/data/DATA_CONTRACTS.md, docs/architecture/TRACEABILITY.md and docs/project/PROGRESS.md. Check branch, head and local changes before edits.
2. Read the [session](../sessions/2026-12-16_data_ml_consolidation.md) and integration report at 7721325. Run the isolated checks there. Do not trust an unknown mart, edit a package, change shared active.json or use private confirmation labels.
3. Next decision belongs to independent integration review of the two runtime fixes. Review only, no automatic commercial action. Projected gap is USD, expected gap orders reviews. Preserve abstention, parts-only growth, monitor-only S7 and dealer consent.
4. Use the [register](../architecture/TRACEABILITY.md) for later scope. Public vintages and coverage, S5, end-to-end evidence, playbook, approvals, operational testing and deployment are outstanding. README governs in case of conflict.
