# AgriIntel AI agent instructions

- Read `CLAUDE.md`, `docs/project/PROJECT_SPEC.md`, `docs/project/IMPLEMENTATION_PLAN.md`, `docs/architecture/ARCHITECTURE.md`, `docs/data/DATA_CONTRACTS.md`, `docs/architecture/TRACEABILITY.md` and `docs/project/PROGRESS.md` before implementation.
- Keep the README specification and requirement status accurate. Do not invent public evidence or measured results; label synthetic, public and assumed data separately.
- Work in one gate or phase at a time. Make surgical changes and add focused tests for behavior that changed.
- Run the AgriIntel gate: full suite, `uv pip check --python .venv/bin/python`, domain checks for touched areas, secret scan and documentation updates before merge.
- Generated data, indexes, models and credentials stay out of Git. Never print or commit secrets.
- Feature branches do not edit `docs/project/PROGRESS.md` or `CHANGELOG.md`; the integration lead reconciles those files.
