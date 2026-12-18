# AgriIntel shutdown checkpoint · 18 December 2026 (latest; read this first)

Full build notes (local, ignored): `~/Projects/AgriIntel-Final-Demo/logs/final/RESUME-2026-12-18.md`. Azure state below is from that note; this checkpoint did not query Azure.

## Branches (all pushed to the private repository)
| Worktree in ~/Projects | Branch | Commit |
|---|---|---|
| AgriIntel-Final-Demo (current build) | integrate/final-demo | 5aa419f |
| AgriIntel-RAG-Final (agent path in the image) | feat/final-agents | 41c4a0d |
| AgriIntel-RAG | fix/p04-remediation | this file's commit |
| AgriIntel-Interview | integrate/interview-app | c84ec80 (WIP saved 18 Dec, untested) |

`feat/public-access`, `feat/public-ui`, `feat/decision-flow`, `feat/final-ai` and `feat/final-ui` are contained in `origin/integrate/final-demo`. No local branch has a commit missing from the remote. Nothing merged in this checkpoint.

## Live system, left unchanged
Azure app `agriintel` (group `agriintel-demo`), revision `agriintel--0000004`, image `sha256:604c57c3...`. It does not contain 5aa419f. Gemini configuration and the weekday 08:00 America/Chicago Slack schedule were not touched.

## Unfinished, only when the owner says to resume
1. Build the r4 image from 5aa419f (`logs/final/r3.sh`, `r3b.sh`; new tag in `logs/final/tag4`).
2. Deploy with `GEMINI_FREE_CONFIRMED=yes SLACK_BRIEFING=1` and without `SLACK_ALERTS`.
3. Confirm the startup log lines listed in the RESUME note.
4. Run the 11 hosted checks in a fresh browser, report each, stop.
Also open: README, PROGRESS and CHANGELOG not reconciled; no merge to main.

## Local only, on disk
- Uncommitted and not source: Product (4 screenshot variants awaiting owner comparison), AgriIntel-AI `data/` (datasets and model candidates), generated manifests in three Copilot session worktrees, `.venv`/`node_modules` links.
- `AgriIntel-Final-Demo/logs/` (2 GB: build logs, Azure CLI profile, checkpoint screenshots). The Azure CLI profile holds sign-in tokens: keep out of Git.
- `AgriIntel-RAG/logs/shutdown-20261217/` and `shutdown-20261218/` (temporary session files, checksummed).

## Resume
```sh
cd ~/Projects/AgriIntel-Final-Demo && git status -sb && git log --oneline -1
cat logs/final/RESUME-2026-12-18.md
claude
```
Prompt: "Read logs/final/RESUME-2026-12-18.md. Report the state and wait; do not build, deploy or rerun tests until I say so."

---

# AgriIntel shutdown checkpoint · 17 December 2026 (Agent 2: RAG, MCP, LangGraph)

The 16 December checkpoint below is kept unchanged; this section covers only Agent 2's workstream since then.

## State
- Worktree `~/Projects/AgriIntel-RAG`, branch `fix/p04-remediation`. Implementation commit `b52f355`, pushed; this checkpoint is the commit on top of it. Not merged, not independently verified.
- Full suite at `b52f355` with private roots and the v2 runtime: 538 passed, 13 skipped (Playwright not installed), 1 xfailed (Product decision store). Not rerun for this documentation-only checkpoint.
- Shared pointers unchanged: `data/gold/active.json` 5711ec09..., `data/index/current.json` ca88471b...

## Completed
P0.4 remediation; token-bounded index; 15 MCP tools; ten playbook actions; three-agent LangGraph; routing, per-agent models, cancel, traces, charts; benchmark runner; ten demonstration journeys. Details: [backend handover](INTELLIGENCE_BACKEND_HANDOVER.md).

## Unfinished and blockers
- Blocked, Product: decision store approves and completes actions with open approvals; browser tests ([handoff](P04_PRODUCT_HANDOFF.md)).
- Not done: full 50 and 136 question runs, reviewed labels and judge agreement, external MCP client check, live test of the model classifier and of different models per agent, conflicting-source detection, table fidelity.
- Application integration (Codex) has not started.

## Exact next implementation step
In `services/ops_store.py` (Product/Codex), refuse `approve`, `assign_owner` and `complete` inside the same transaction unless the stored recommendation is `verified` with no unresolved approval. Acceptance: `tests/agents/test_evaluation_tools.py` strict xfail passes, then remove its marker. Then follow section 8 of the backend handover.

## Local-only files (git-ignored, on disk, not backed up remotely)
- `logs/shutdown-20261217/`: copy of the session scratch scripts, task outputs and the replay copy of the independent safety harness (private: keep out of Git), with SHA256SUMS.
- `logs/`: private data roots `p04-v2-root` and `reg-root` (the latter links into `AgriIntel-AI/data`), index `idx_43f1ae99b483`, request traces, full-suite, ablation, safety-replay and benchmark-smoke output. `git clean -x` would delete all of it.

## Resume
```sh
cd ~/Projects/AgriIntel-RAG
git status -sb && git log --oneline -3
git ls-remote origin refs/heads/fix/p04-remediation
(cd logs/shutdown-20261217 && shasum -a 256 -c SHA256SUMS --quiet)
claude --model sonnet --name agent2-rag --add-dir /Users/kanishkagupta/Projects/AgriIntel-AI/data
```
Prompt: "Read docs/handover/SHUTDOWN_CHECKPOINT.md and docs/handover/INTELLIGENCE_BACKEND_HANDOVER.md on fix/p04-remediation. Do not regenerate data, retrain, merge or change shared pointers. Report the state, then wait for my instruction."

---

# AgriIntel shutdown checkpoint · 16 December 2026

**Resume with the integration lead first.** P0.3 closed at [d25be7d](../ML_READINESS_INDEPENDENT.md), approved for RAG and MCP integration subject to documented capability limitations. This permits downstream integration only. Shared Gold remains syn-interview-s42-v1a.2-00e438b8bd. No release, activation, consolidation or new development occurred in this checkpoint.

## Git inventory before this documentation commit

All 17 HEADs were reachable on origin. Zero unmerged entries or local-only branch commits. The integration tip advances by this checkpoint. Use `git log -1 -- docs/handover/SHUTDOWN_CHECKPOINT.md` to locate it. Paths below use ~/Projects unless marked temporary or session.

| Worktree | Branch or detached HEAD | Commit | Preservation |
|---|---|---|---|
| AgriIntel-AI | integrate/verified-handover | d25be7d | Matched origin. Local data directories below |
| AgriIntel-Data | feat/data-engineering | ac5770c | Matched |
| AgriIntel-DQ | docs/data-quality-audit | d7c41b8 | Matched |
| AgriIntel-Lead | docs/agent-instructions | 860c39f | Behind 029d123 by 11 |
| AgriIntel-ML | feat/ml-validation | 5e8cf57 | Matched |
| AgriIntel-Product | feat/product-engineering | ef8cd52 | Behind 62badf9 by three. Four changed screenshots saved |
| AgriIntel-RAG | feat/agentic-rag | b06f283 | Matched |
| /private/tmp/agriintel-data-v2-reconcile | reconcile/data-v2 | 53fa9a6 | Matched |
| /private/tmp/agriintel-ml-gate | detached | 77d0ae0 | Nine changed manifests privately saved |
| /private/tmp/agriintel-p03 | detached | 8f46391 | Clean |
| /private/tmp/agriintel-p03-final | detached | 8f46391 | Clean |
| /private/tmp/agriintel-p03-tip | integrate/p03-launch-integrity | 7a46041 | Matched |
| /private/tmp/agriintel-pr18 | detached | 029d123 | Clean |
| /private/tmp/agriintel-v2-final | detached | ac4a02a | Clean |
| session clean-main | detached | 613e7d7 | Public document manifest saved |
| session pr13 | detached | 10a360a | Public document manifest saved |
| session readiness-532 | detached | 532f7fd | Two generated manifests saved |

Temporary checkouts may vanish at reboot. Their commits are remote, and modified files were copied with binary patches. Full original paths are in the local backup's worktrees.txt. No checkout was reset, removed or merged. Product's local PNGs 03, 04, 05 and 12 differ from origin. Three also changed upstream. Keep the local variants until the Product owner compares them. Do not replace newer evidence blindly.

## Persistent local inventory

Paths are relative to AgriIntel-AI unless otherwise stated. These are local disk copies, not a remote artifact backup.

- Untracked `data/candidates/schema-v2/` contains syn-interview-s42-v2.0-3a0ed2a85d, syn-interview-s7-v2.0-61868c870f and syn-interview-s2026-v2.0-dffae65623. Each has Bronze, warehouse.duckdb, evidence and checksums. Seed 42 is the approved model input. `data/gold/` retains the earlier dev and interview warehouses. Shared active.json SHA256 is 5711ec09e4b11a2e99609080839b351f664625f99de871838a299a4d47650da2.
- `../AgriIntel-Data/data/models/s42-v2-a3ef88e10f7e/` contains corrected models, policy, evidence and marts/marts-3a0ed2a85d-3dbd6594. Runtime 5972952, handover ac5770c. Untracked `data/model_candidates/packages/` retains s42-v2-a292bf340d1f and s42-v2-9c067ff8d62e. Earlier marts, study and models remain under `data/model_candidates/s42-v2/`. Historical packages are not activation candidates.
- Untracked `data/reports/` holds agriintel_data_profile_v2.html, agriintel_data_profile_v1a4.html and ml_evaluation_v2.html. Frozen metrics take precedence over the historical HTML. See `../AgriIntel-Data/artifacts/evaluation/ml/v2/` and corrected package evidence.
- Public files under `../AgriIntel-RAG/data/bronze/public/documents/`, Silver and knowledge_base in the same data tree. `data/index/` contains idx_1360bcb78f03 (current) and idx_d0a3b968a3e3. RAG evaluation records live in `../AgriIntel-RAG/evaluation/results/`. Product screenshots remain in `../AgriIntel-Product/docs/screenshots/`. Local decisions database is `data/ops/ops.sqlite`.
- Ignored `data/ops/shutdown-20261216/` contains 185 checksummed files. Under tmp/agriintel-v2-release are three prepared dataset archives and RELEASE_SHA256SUMS. tmp/ig-release contains the older a292bf340d1f quarantine archive and MODEL_SHA256SUMS. Do not release it. The corrected package is a directory. Other folders hold historical warehouses, evaluation evidence, screenshots, unchanged pointer and SQLite copies, and edits with changes.patch per dirty checkout.
- Owner-only storage outside all worktrees is `~/Library/Application Support/AgriIntel/PrivateVerification/20261216/`. The 592 checksummed files include independent confirmation datasets, labels, results, verification scratch files and detached gate manifests. Keep separate from development, Git and release bundles. All backup copies matched source SHA256. All four archived packages matched their supplied lists. Originals remain in place.

## Restart

Run in Terminal. These commands only inspect state. Missing scratch worktrees do not require pruning.

```sh
cd ~/Projects/AgriIntel-AI
git worktree list
git status -sb
git log -1 --oneline
git ls-remote --heads origin integrate/verified-handover feat/product-engineering
git -C ../AgriIntel-Product status -sb
shasum -a 256 data/gold/active.json
cmp data/gold/active.json data/ops/shutdown-20261216/snapshot/gold/active.json
(cd data/ops/shutdown-20261216 && shasum -a 256 -c SHA256SUMS --quiet)
(cd "$HOME/Library/Application Support/AgriIntel/PrivateVerification/20261216" && shasum -a 256 -c SHA256SUMS --quiet)
git show ac5770c:docs/handover/CONTEXT.md
git show b06f283:docs/handover/RAG_MCP_AGENTS_HANDOVER.md
git log -3 --oneline origin/feat/product-engineering
```

Read AGENTS.md, the project instructions, [the final decision](../ML_READINESS_INDEPENDENT.md) and [closure record](../sessions/2026-12-16_independent-ml-closure.md). The Data and ML handovers at ac5770c under docs/handover predate approval. d25be7d supersedes their pending status. Product has an earlier session note but its current dedicated handover is outstanding. After the lead checks state, resume Product handover and resolve screenshot ownership before scheduling full consolidation. Owner decisions remain on evidence selection, consolidation sequence, release and activation. Do not start downstream implementation or change the shared pointer on restart.
