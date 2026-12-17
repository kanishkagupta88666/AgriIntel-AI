# AgriIntel AI agent instructions

- Read `CLAUDE.md`, `PROJECT_SPEC.md`, `IMPLEMENTATION_PLAN.md`, `docs/ARCHITECTURE.md`, `docs/DATA_CONTRACTS.md`, `docs/TRACEABILITY.md` and `PROGRESS.md` before implementation.
- Keep the README specification and requirement status accurate. Do not invent public evidence or measured results; label synthetic, public and assumed data separately.
- Work in one gate or phase at a time. Make surgical changes and add focused tests for behavior that changed.
- Run the AgriIntel gate: full suite, `uv pip check --python .venv/bin/python`, domain checks for touched areas, secret scan and documentation updates before merge.
- Generated data, indexes, models and credentials stay out of Git. Never print or commit secrets.
- Feature branches do not edit `PROGRESS.md` or `CHANGELOG.md`; the integration lead reconciles those files.
