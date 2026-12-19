# 18 December 2026 · Final Demo restart

> **Historical record.** The pending items below were completed: r4 and r5 were built, deployed and checked, and the work is on `main`. Current state: [final handover](FINAL_PROJECT_HANDOVER.md).

Branch `integrate/final-demo`. Source `5aa419f` is pushed. This documentation checkpoint follows it. Visitor submission and dashboard fixes, evidence rendering and durable Gemini usage limits are saved. The earlier local packaging notes below predate the live deployment.

At shutdown no project application, test or Docker build was running. No new tests, build or deployment. The last saved cloud state was revision `agriintel--0000004` (r3), which predates these source fixes. Preserve the live ledger, Gemini configuration and weekday 08:00 Central Slack schedule. No cloud state was changed or rechecked for shutdown.

Resume locally with

```sh
cd ~/Projects/AgriIntel-Final-Demo
git status -sb
git log -2 --oneline
open -t logs/final/RESUME-2026-12-18.md
```

Keep local notes private. Evidence and scripts remain in logs/final/checkpoint-2026-12-18, with other results under logs/journey and logs/ui-check. Preserve logs/amd, logs/demo, logs/azcli, sibling worktrees and existing caches.

Resume prompt — Read the private December 18 resume note. Reconcile the last recorded Azure revision with source 5aa419f and review the pending r4 package and 11 hosted checks. Do not repeat completed work or change deployment, Gemini or Slack without fresh authorization.

---

# AgriIntel shutdown checkpoint · 16 December 2026

**Resume with the integration lead first.** P0.3 closed at [d25be7d](../ml/ML_READINESS_INDEPENDENT.md), approved for RAG and MCP integration subject to documented capability limitations. This permits downstream integration only. Shared Gold remains syn-interview-s42-v1a.2-00e438b8bd. No release, activation, consolidation or new development occurred in this checkpoint.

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

Read AGENTS.md, the project instructions, [the final decision](../ml/ML_READINESS_INDEPENDENT.md) and [closure record](../sessions/2026-12-16_independent-ml-closure.md). The Data and ML handovers at ac5770c under docs/handover predate approval. d25be7d supersedes their pending status. Product has an earlier session note but its current dedicated handover is outstanding. After the lead checks state, resume Product handover and resolve screenshot ownership before scheduling full consolidation. Owner decisions remain on evidence selection, consolidation sequence, release and activation. Do not start downstream implementation or change the shared pointer on restart.

## Product demo restart · feat/product-demo

Cloud checkout /workspace/AgriIntel-AI. Implementation 7f79fe1 was clean and matched origin. See [session results](../sessions/2026-12-17_product-demo.md) and [runbook](../../deploy/README.md). The scoped drawer, dashboard, Docker sample and guarded delivery configuration are saved. The sample server and measuring parent stopped. No model, index, warehouse, mart or active pointer changes. Mac-only worktrees remain outside this checkpoint.

Private local archive logs/react-product/shutdown-7f79fe1 contains temporary helpers, measurements, test logs, captures, offline review, recording and a verified SQLite backup with SHA256SUMS. Original logs/react-product/sample.sqlite stays in place. Do not commit the archive. Committed screenshots and recording are under docs/screenshots/demo.

Resume in this cloud checkout with the following commands. Stop if the branch is unexpected or there are local changes.

```sh
cd /workspace/AgriIntel-AI
git status -sb
git fetch origin feat/product-demo
git rev-parse HEAD FETCH_HEAD
/tmp/product/bin/python -m frontend.server --sample
```

Next on the isolated Mac host, verify that R and D point to the existing approved preview and runtime, with a clean checkout of this feature branch. Preserve any Mac-only modifications. Run the v2 browser check without the agent first. Only then connect the pinned agent runtime and check MCP evidence, citations and abstention. The approved files and offline index are absent in Cloud. Slack, tunnel and CI remain unconfigured. No activation or regeneration.
