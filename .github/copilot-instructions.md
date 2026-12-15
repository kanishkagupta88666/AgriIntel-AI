# Copilot instructions for AgriIntel AI
Follow `AGENTS.md` (ownership, rules, definition of done) and `CLAUDE.md` (canonical). In short:

- Python 3.11, pandas 3 (text dtype is `str`), DuckDB, Pydantic v2, Streamlit and Plotly. Use the project venv; pinned versions are in `requirements.lock`. Ask before adding a dependency.
- Enterprise data is synthetic, public data is real and cited, and assumptions are labelled. Never invent numbers, sources, dates, citations or test results.
- Missing is never 0. Predictions are never observations. A stale snapshot is never shown as current. Use the states in `contracts/models.py`.
- Don't edit `validation/`, `contracts/`, `tests/independent_validation/`, `PROGRESS.md` or `CHANGELOG.md` from a feature branch. Never weaken a check or threshold to pass.
- No secrets in code, logs or tests; `.env` is untracked.
- No push to `main`, merge, force-push or history rewrite.
- Before finishing: `pytest tests -q -rxs` and `uv pip check`; report skips as not run, and update your README section and session report.
