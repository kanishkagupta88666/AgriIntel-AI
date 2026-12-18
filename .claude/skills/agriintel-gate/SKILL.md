---
name: agriintel-gate
description: Use when finishing a task, committing a checkpoint, writing a session report or preparing a merge in any AgriIntel AI worktree. Defines which checks to run, what counts as evidence and what must be documented.
---

# AgriIntel gate

Pick a level, run it, read the output, then report exact numbers. A check that didn't run is reported as **not run**, never as passed. Use with superpowers:verification-before-completion and superpowers:test-driven-development; this skill only adds what is specific to this project.

| Level | When | Run |
|---|---|---|
| Targeted | After each numbered task | A, plus the rows of B for what you touched, plus D |
| Full | Before a merge, snapshot publish or demo | Everything, on the merged tree |

Run from the worktree root: `PY=.venv/bin/python`

## A. Tests
```bash
$PY -m pytest tests -q -rxs        # list every xfail and skip in the report
uv pip check --python $PY
```
An `xfail(strict=True)` marks a known defect. Once your fix makes it pass, report that: the integration lead removes the marker after confirming the pass. Never loosen a test.

## B. Domain checks
| Area | Check | Must hold |
|---|---|---|
| Dataset | `$PY -m validation.run --data-dir <build dir> --report artifacts/validation/<build_id>.json` | Exit 0 with the default limits, for every seed you test. Report pass, fail, warn and skip counts. Never edit records after generation to pass |
| Validator independence | `grep -rnE "(from\|import) +pipelines" src/validation/ tests/independent_validation/` | No matches. Only the integration lead edits `src/validation/` |
| Leakage | Run `src/validation/leakage.py` checks on every feature table | Truncation invariance, label window, split purge and target-known-at-origin pass |
| Models | Compare with the baseline on the test split | Report row counts, base rate, both models' metrics and calibration. Keep the baseline if it wins |
| MCP | Test starts the server as a separate process and calls each tool through the protocol client | Direct service result equals MCP result |
| RAG evidence | Retrieval tests at a fixed `knowledge_as_of` | No later-dated document returned, undated ones flagged, every citation resolves to a stored chunk |
| LLM | `$PY scripts/gemini_smoke.py` (one paid call; full gate only) | Exit 0. Exit 2 means no key: report live evaluation as blocked. Never count fallback or mock output as AI results |
| Charts and metrics | Same scope through the service, the MCP tool and the plotted figure | Identical values, units, build ID and `evidence_id`; forecasts labelled |

Wholesale revenue excludes historical receipts (C0.1). `validation.checks.in_period_wholesale_usd` is the independent reference.

## C. Security
```bash
git status --short && git ls-files | grep -E '(^|/)\.env($|\.)|\.(pem|key|duckdb|parquet|sqlite3?)$' | grep -v '\.env\.example$'
git log -p origin/main..HEAD | grep -nE 'AIza[0-9A-Za-z_-]{20}|gh[pousr]_[0-9A-Za-z]{20}|github_pat_[0-9A-Za-z_]{20}|(^|[^A-Za-z])sk-[0-9A-Za-z_-]{20}|hooks\.slack\.com/services/T|BEGIN [A-Z ]*PRIVATE KEY'
git diff --stat origin/main -- .gitignore .claude/settings.json
```
The last two must print nothing, and the first must print only files you expect. Check a key's presence, never its value.

## D. Documentation
- **README:** update the sections you own. Status words are Implemented and verified, Implemented but unverified, Partially implemented, Missing, Blocked.
- **Folders:** for each new significant folder, record purpose, inputs, outputs and how to verify it. Keep the section 24 tree true.
- **Partitions:** record actual rows, bytes, layer and physical partitioning, and ML split sizes. Keep these four concepts separate.
- **Insights:** add commercial and technical findings to your session report with evidence, period, source label (synthetic, public, assumption) and limitation. The lead copies them to `docs/project/INSIGHTS_REGISTER.md`.
- **Session report:** `docs/sessions/YYYY-MM-DD_<agent>_<branch-slug>_<topic>.md`, with the fields listed in `CLAUDE.md`, including commands and real output.
- Feature branches don't edit `docs/project/PROGRESS.md` or `CHANGELOG.md`.

## E. Checkpoint
1. Stage files by name and read `git diff --cached --stat`.
2. Commit, one logical change per commit, stating test counts and known failures.
3. Run section C, then push your own feature branch: `git push origin HEAD`.
4. Never merge, rebase published commits, force-push or push to `main`. The integration lead merges.

## Report format
```
Gate: targeted | full    Branch/commit:    Build ID:
Tests: x passed, y failed, z xfailed (names)
Checks: <name>: pass | fail | not run (why)
Open defects and blockers:
```
