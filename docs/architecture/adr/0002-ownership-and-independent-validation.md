# ADR 0002: Worktree ownership and validator independence
Status: accepted 2026-12-13 (ownership approved by the project lead).

**Decision**
- Three agent sessions: Data and ML (`AgriIntel-Data`), Agentic AI (`AgriIntel-RAG`), Product (`AgriIntel-Product`, new). The integration lead works on `main`.
- `AgriIntel-ML` is kept as the independent validation worktree. Only the integration lead edits `validation/` and `tests/independent_validation/`. The P0.1 draft had given both to Agent 1.
- The lead owns `contracts/`, dependency files, `scripts/` and the project skill.

**Why.** Agent 1 now builds the data and the models. If it could also edit the checks that judge them, a pass would prove little. Separate worktrees keep one owner per branch.

**Consequences.** If Agent 1 thinks a check is wrong, it stops and reports the failing rows instead of changing the check. This costs a round trip and is meant to.
