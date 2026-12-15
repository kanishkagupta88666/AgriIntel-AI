# AGENTS.md: rules for every coding agent on AgriIntel AI
`CLAUDE.md` is the canonical project instruction file. This file restates what any agent (Claude Code, Codex, GitHub Copilot or another) needs before changing anything. Where they differ, `CLAUDE.md` wins.

## What this project is
AgriIntel AI is a commercial-intelligence proof of concept for an agricultural-equipment manufacturer and its dealers. Enterprise data is **synthetic**; public market data and documents are **real and cited**. It is not affiliated with or endorsed by AGCO, and contains no real AGCO confidential data or real customer identities. Read `PROJECT_SPEC.md`, `docs/ARCHITECTURE.md`, `docs/DATA_CONTRACTS.md`, `docs/INTERFACE_CONTRACTS.md`, `IMPLEMENTATION_PLAN.md` and `PROGRESS.md` before implementing.

## Ownership (from 2026-12-15)
| Owner | Branch, worktree | Owns |
|---|---|---|
| Claude, Data and ML | `feat/data-engineering`, `AgriIntel-Data` | `pipelines/` (except `pipelines/public_data/`), `database/`, `models/`, `services/metrics.py`, `services/predictions.py`, published snapshots and model artifacts |
| Codex, product engineering (AGCO Connect-inspired) | `feat/product-engineering`, `AgriIntel-Product` | `app.py`, `ui/`, `automation/`, `services/ops_store.py`, `.streamlit/`, `tests/ui/`, `tests/e2e/` |
| RAG, MCP and agent workflow | `feat/agentic-rag`, `AgriIntel-RAG` | `rag/`, `mcp_server/`, `agents/`, `pipelines/public_data/`, `evaluation/`. **Paused:** preserved, no new work during Data and ML remediation |
| Integration lead | `main`, `docs/*`, `integrate/*` | `validation/`, `contracts/`, `tests/independent_validation/`, `tests/contracts/`, `docs/INTERFACE_CONTRACTS.md`, `README.md` reconciliation, `PROGRESS.md`, `CHANGELOG.md`, `docs/TRACEABILITY.md`, `docs/INSIGHTS_REGISTER.md`, dependencies, merges |

Request changes to files you don't own in your session report; don't edit them. Don't modify another agent's worktree.

## Non-negotiable rules
- Never fake data sources, metrics, tool traces, citations, availability dates or test results. Label every number synthetic, public or assumption, and keep observations, predictions, scenarios and hypotheses distinct.
- Missing is never 0. Use the contract's `availability` and `freshness` states (`contracts/models.py`).
- Never weaken validation, leakage checks or test thresholds to make something pass. A strict xfail stays until the lead confirms the fix.
- Don't tune the synthetic generator to improve model metrics; no label may be a deterministic function of its predictors.
- No unrestricted SQL from an LLM; MCP tools are typed, read-only and allowlisted (ADR 0004).
- Secrets: never print, commit or log them; `.env` stays untracked. `.gitignore` and `.claude/settings.json` change only on `main`.
- Large generated data stays out of Git.
- Git: work on your own branch; never push to `main`, merge, force-push or rewrite published history. The integration lead merges.

## Definition of done
Implementation, execution, tests, documentation and a local commit. Run from the worktree root:
```bash
.venv/bin/python -m pytest tests -q -rxs      # report every skip and why; a skip is not a pass
uv pip check --python .venv/bin/python
```
Data changes also run `python -m validation.run`, `python -m validation.reconcile` and `python -m validation.dataset_audit` on seeds 42, 7 and 2026. Update the README sections you own and write `docs/sessions/YYYY-MM-DD_<agent>_<branch-slug>_<topic>.md` (objective, changes, commands with real output, results, limitations, next steps). Feature branches don't edit `PROGRESS.md` or `CHANGELOG.md`. If verification is blocked, say so explicitly.
