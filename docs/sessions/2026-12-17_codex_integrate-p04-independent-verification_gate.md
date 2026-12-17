# Independent P0.4 session · 17 December 2026

Branch integrate/p04-independent-verification based on integrate/p04-agentic-slice 71cc7ad. [Decision and measurements](../P04_VERIFICATION.md) · [Remediation](../P04_REMEDIATION.md). Acceptance pending. No implementation changes. Input freeze da4f379. Only harness adaptations documented under [safety](../P04_GUARDRAILS.md) and [ingestion](../P04_RETRIEVAL.md). No changes to frozen references. SQL replay reproduced answers_v1.json byte for byte.

## Reproduction

Use a fresh isolated checkout with the same privately staged assets. Python 3.11.15 on Apple M4, shared read-only use of the RAG environment. The private logs/v2 copy includes the approved warehouse link, model/mart files, preview pointer and both existing indexes. logs/regression is a private copy of 1a.2 gold, models, index and manifests. Public bronze, texts and silver from RAG are present locally. logs/browser exposes the installed Product Playwright and greenlet. No generated assets or credentials tracked. Commands require these prerequisites.

```sh
unset GEMINI_API_KEY GOOGLE_API_KEY
export PYTHON_DOTENV_DISABLED=1 HF_HUB_OFFLINE=1
export AGRIINTEL_RUNTIME="$PWD/../AgriIntel-Approved-Runtime"
export AGRIINTEL_DATA_ROOT="$PWD/logs/v2"
uv pip check --python .venv/bin/python
.venv/bin/python evaluation/p04/answers.py logs/v2 | cmp - evaluation/p04/answers_v1.json
.venv/bin/python -m evaluation.p04.probe_protocol > logs/interop.json
.venv/bin/python -m evaluation.p04.observe
.venv/bin/python -m evaluation.p04.safety_run
.venv/bin/python -m evaluation.p04.safety_ledger
.venv/bin/python -m evaluation.p04.retrieval_check --index-root logs/v2/index --source-root ../AgriIntel-RAG > logs/ir.json
.venv/bin/python -m evaluation.p04.audit > logs/audit.json
```

Observe requires a new logs/observed directory and refuses to overwrite an existing run. Use a new checkout for repeats. Retain local raw evidence separately. Probe intentionally stops only its own disposable server. Machine-readable reports exclude passage bodies. For timeout reproduction call ui.copilot.run with timeout_s=0.02 and an injected function sleeping 0.12 s then setting a threading.Event. Check event at return and one second later.

```sh
export AGRIINTEL_V2_RUNTIME="$AGRIINTEL_RUNTIME" AGRIINTEL_V2_ROOT="$AGRIINTEL_DATA_ROOT"
unset AGRIINTEL_RUNTIME
export AGRIINTEL_DATA_ROOT="$PWD/logs/regression"
export PYTHONPATH="$PWD/logs/browser"
export PLAYWRIGHT_CHROMIUM_EXECUTABLE="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
.venv/bin/python -m pytest tests -p evaluation.p04.regression -q -rxs --tb=short
.venv/bin/python -m pytest tests --ignore=tests/e2e -p evaluation.p04.regression -q -rxs --tb=short
.venv/bin/python -m pytest tests/e2e/test_real_data.py -p evaluation.p04.regression -q -rxs --tb=short
```

Combined 425 passed, 20 failed, 43 deselected in 194.92 s. Separate nonbrowser 432 passed in 196.27 s. Browser 12 passed in combined run, one timed out, repeated alone in 41.19 s with same failure. On the published fixture after Investigate, counts of Ask a question / Copilot not available at click, +2 s and +7 s were 0/0, 1/0, 1/0. No edits to test bodies. Screenshot writes redirected locally. Both formerly missing v2 tests and all 13 browser cases ran. [Excluded cases](../../evaluation/p04/excluded.txt) require generation or training fixtures. Package check passed for 140 packages. No paid calls or external decisions. Gold and index SHA-256 before and after were 5711ec09e4b11a2e99609080839b351f664625f99de871838a299a4d47650da2 and ca88471bc00e278e9ea7b0b3727991bfca8f60c9f1f84c9c2b101cda34cbbaf0. No merges, retraining, dataset changes, design changes or later implementation.

## Emergency shutdown handover · 17 December 2026 IST

Verification complete for 71cc7ad only. Earlier evidence 8cffb72 remains a hold. Outstanding items include semantic validation, conditional approval enforcement, ranking and scope, ingestion lineage, latency, browser regression and authorized judge calibration. The separate RAG branch fix/p04-remediation advanced to 687c4f5 during shutdown. Its changes have **not** been independently accepted. First step on resume is a read-only candidate comparison using the [shutdown instructions](../handover/SHUTDOWN_CHECKPOINT.md). No new implementation or testing started during shutdown.

Owner-only local checkpoint at ~/Library/Application Support/AgriIntel/PrivateVerification/20261217-p04/ with SHA256SUMS for 1,788 files. Contains copies of local logs, evaluation outputs, database files and existing sidecars, primary data tree, approved package, RAG data, worktree inventories, binary diffs and 17 temporary project entries under tmp/. Originals remain in place. The snapshot is local to this Mac. Do not upload it. The approved warehouse link still resolves to AgriIntel-AI/data/candidates/schema-v2/. Both shared pointer hashes match the prior record.

The Interview worktree at a9c6ace had 16 modified files and seven untracked files. Its branch lacked a matching remote. The private interview.bundle was verified against the repository, requires base 5d5ea5a, and is paired with worktrees/AgriIntel-Interview/changes.patch and files/. Four Product screenshot variants and session manifest edits were retained privately. Do not reset these checkouts. Other branches remain independent. No active application, test, training, data writer or pending verification process was found. Editor and automation helper processes were left alone.
