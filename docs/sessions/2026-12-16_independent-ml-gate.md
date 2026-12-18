# Integration lead · independent verification · 2026-12-16

[Decision and evidence](../ml/ML_READINESS_INDEPENDENT.md). Started from b2368f6 on integrate/verified-handover. No tracked edits at handoff. The detached /tmp/agriintel-ml-gate was 77d0ae0. No associated running process found. /tmp/agriintel-confirmation-scenarios/scenarios_v2.json has successful validator exits for baseline and seven implemented scenarios. All six confirmation builds completed sufficiently to verify manifests and contents. No completed independent S7 score record located. Past shell exit codes and exact interruption point cannot be reconstructed. Resumed at checksum verification and scoring without rebuilding.

PRs #19 (integration), #20 (reconcile/data-v2, 53fa9a6) and #21 (launch integrity, 7a46041) were open. #20 and integration diverged 20 versus 1 commits before this change, overlapping README and progress history. #20 and implementation diverged 4 versus 12 commits. Preserve a414950 and reconcile changes selectively. No merge, activation or publication.

## Reproduction

Run from the integration checkout. Local scratch files in /tmp/ig-release/private contain confirmation identifiers, exact fitted parameter exports, scripts, logs, criteria and screenshot. Keep private and retain separately before temporary storage expires. No seeds or labels in Git.

```sh
export R=$PWD P=$PWD/data/model_candidates/packages/s42-v2-a292bf340d1f
export UV_CACHE_DIR=/tmp/agriuv PYTHONDONTWRITEBYTECODE=1
git status -sb
git worktree list
git ls-remote origin refs/heads/feat/data-engineering
gh pr list --state all --limit 6 --json number,state,headRefName
(cd "$P" && shasum -a 256 -c SHA256SUMS)
(cd /tmp/agriintel-v2-release && shasum -a 256 -c RELEASE_SHA256SUMS)
for f in /tmp/agriintel-v2-release-test/* data/candidates/schema-v2/*; do .venv/bin/python scripts/verify_artifact_integrity.py --root "$f" --kind package; done
for f in "$P"/models/*; do .venv/bin/python scripts/verify_artifact_integrity.py --root "$f" --kind model; done
uv pip check --python .venv/bin/python
.venv/bin/python -m pytest tests -q -rxs
cd ../AgriIntel-Data
export PYTHONPATH=$PWD
uv pip check --python .venv/bin/python
.venv/bin/python -m pytest tests -q -rxs -p no:cacheprovider
.venv/bin/python -m models.study.package --verify "$P"
for f in /tmp/ig.py /tmp/ig-win.py /tmp/ig-m.py /tmp/ig-stat.py /tmp/ig-extra.py /tmp/ig-service.py; do .venv/bin/python "$f"; done
```

Implementation 338 passed in 78.86 s, integration 268 in 34.22 s. Four public-file skips each. Both environments compatible, 140 packages each. Missing policy compatibility initially caused TypeError. Integration verifier now rejects cleanly with regression coverage. No implementation edits.

Preview root data/model_candidates/s42-v2 only. All ten matching mart counts reconciled to manifest. Tested 20 calls including ten common calls, both rankings, four score lists, inactive customers, comparison, allocation, anomalies and scenario. No exceptions on two passes. Cold p50/p95 19.082/116.864 ms, warm .027/.041 ms, serialized estimate 1,717,868 bytes, limits 512 entries/64 MiB/3,600 s. Single local run, no SLA claim. Tests cover TTL, invalidation, missing/stale states and input policies. On-demand explanations returned seven rows each for four learned rankers with bundle identity. Sample revenue and demand contribution sums differed from raw margins by 2.0e−7 and 1.59e−6. Joblib used logical CPU count after a physical-core warning.

Headless Chrome via local Playwright opened data/reports/ml_evaluation_v2.html, byte-identical to package. 30 h2 headings, risk filter 67 visible blocks, reset and forced lazy drawing of 181 charts, 543 main SVG elements. First chart screenshot ig-chart.png. Training risk share 0.683772 and logistic confusion heatmap matched study counts. Rendering and representative checks do not certify every plotted series or visual layout.

## Owner-only release preparation

Existing /tmp/agriintel-v2-release archives passed outer checks and previously extracted copies passed inner verification. Local quarantine archive created with `tar -czf /tmp/ig-release/s42-v2-a292bf340d1f.tar.gz -C "$P/.." s42-v2-a292bf340d1f`. SHA256 3bfd4dacd8d3a436b0ab5656d3d3d754c62d57b59b13fa49acc62618f1d58dfd. Outer MODEL_SHA256SUMS verified. This archive omits the separate mart and fails policy compatibility. Do not release it.

After remediation, independent approval and explicit owner authorization only, stage the corrected assets using the following template. Never upload the private scratch directory. Activation requires the verified Gold warehouse, marts and model folders installed under the same root, a validated new pointer with publication timestamp and a rollback copy. No safe bundled activation CLI was verified. The final two commands describe atomic pointer replacement only after those prerequisites.

```sh
gh release create "$APPROVED_TAG" --draft --target "$APPROVED_COMMIT" /tmp/agriintel-v2-release/*.tar.gz /tmp/agriintel-v2-release/RELEASE_SHA256SUMS "$APPROVED_MODEL_ARCHIVE" "$APPROVED_CHECKSUMS" "$APPROVED_MART_ARCHIVE"
gh release edit "$APPROVED_TAG" --draft=false
cp -p "${GOLD_ROOT:?}/active.json" "$GOLD_ROOT/active.$APPROVED_TAG.backup"
mv "$GOLD_ROOT/approved.$APPROVED_TAG.json" "$GOLD_ROOT/active.json"
```
