# AgriIntel AI Copilot instructions

- Follow `CLAUDE.md` and `AGENTS.md`. The implementation lead owns `src/validation/`, `docs/architecture/TRACEABILITY.md`, `docs/project/PROGRESS.md` and `CHANGELOG.md` only when merging work.
- Preserve the README's full project narrative and all mandatory requirements.
- Use real commands and measured outputs. A skipped or unavailable check is not a pass.
- Synthetic records, public sources and assumptions must remain explicitly labeled.
- Do not publish or activate a snapshot when the unchanged validator, reconciliation or an applicable gate is failing.
- Use existing Python `.venv`, `uv`, Pytest, DuckDB and project scripts. Do not add dependencies unless the manifest and compatibility have been checked.
