# Changelog
Maintained by the integration lead on `main` (see CLAUDE.md, Parallel ownership).

## 2026-12-13
### Added
- Canonical `.gitignore`. It is ordered as ignore rules, then exceptions, then never-track rules, so secrets, browser auth state and caches always take precedence over exceptions.
- Shared, sanitized `.claude/settings.json` with the project plugin set.
- Documentation protocol and shared-configuration rules in `CLAUDE.md`.
- `docs/sessions/` with the first session report.

- `README.md`: the confirmed v2.0 specification, committed unmodified and then updated with audited status.
- `docs/INTERFACE_CONTRACTS.md`, `docs/DEPENDENCIES.md`, `docs/INSIGHTS_REGISTER.md` and `docs/plans/2026-12-13_parallel-launch.md` (proposals awaiting approval, except the register).

- `requirements.txt`, `requirements-dev.txt`, `requirements.lock`: one dependency set for every worktree.
- `contracts/models.py`: typed models shared by all workstreams, with 18 tests.
- `.claude/skills/agriintel-gate/`, `scripts/gemini_smoke.py`, `.env.example`.
- `docs/adr/` 0001 to 0003: data contract rulings, ownership and validator independence, dependencies and runtime LLM.

### Changed
- Contract rulings C0.1 to C0.5 decided; C0.4 narrowed to targets through 2027-01.
- `validation/` belongs to the integration lead, not Agent 1.
- `PROJECT_SPEC.md`, `IMPLEMENTATION_PLAN.md`, `docs/ARCHITECTURE.md` and `docs/DATA_CONTRACTS.md` aligned with README v2.0.

### Notes
- No application features yet. Feature-branch changes are listed in their pull requests.
