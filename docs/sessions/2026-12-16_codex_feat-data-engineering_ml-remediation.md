# S42 remediation · 2026-12-16 · Codex · feat/data-engineering

Session P0.3-R2 addressed the b458d09 rejection of a414950. Implementation eb6af9f. [Blocker matrix, measured results, model IDs and rehearsal](../ml/ML_REMEDIATION.md). The local read-only handover directory is `~/Projects/AgriIntel-Data/data/models/s42-v2-a3ef88e10f7e`. Its 58 entries are bound by the committed remediation_digest.json. Original package s42-v2-a292bf340d1f remains unchanged.

The models/study replay and remediation modules reuse the reviewed estimators, rebuild validation Platt parameters for the opportunity bundle and package evidence. services/integrity.py checks the committed pin before serving. The Gold builder applies policy before writing prediction marts. README and historical cards direct readers to the new decision record. No dataset, partition or label changes. The validation prospect precision drop justified limiting replacement to review. S7 remains monitor-only.

Commands used the project venv. Run the following in a fresh scratch location only for reproduction. SRC is the reviewed package, BASE the approved S42 preview. WORK is an empty existing directory. STAGE must be absent. Assembly writes a new integrity pin, so run it in a disposable checkout. For verification of the delivered package use only the rehearsal in the matrix.

```sh
.venv/bin/python -m models.study.package --verify "$SRC"
.venv/bin/python -m models.study.replay "$SRC" "$BASE" "$WORK"
.venv/bin/python -m models.study.remediation "$SRC" "$BASE" "$WORK" "$STAGE"
ML_PREVIEW="$STAGE" .venv/bin/python -m pytest -q
uv pip check --python .venv/bin/python
```

Full suite 345 passed, four skipped in 78.10s. All 140 packages compatible. The b458d09 verify_artifact_integrity.py model check passed for five folders. Staged diff credential-pattern scan and whitespace check passed. The sealed quarantine rehearsal passed seven tests in 5.62s and verified byte-identical temporary pointer restoration. No shared activation, publication or RAG work. Independent field-level review and final gate remain with integration. No fresh holdout or production rollback claim.
