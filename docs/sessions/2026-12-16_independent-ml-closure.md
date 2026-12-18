# P0.3-R5 · Independent closure · 16 December 2026

**APPROVED FOR RAG AND MCP INTEGRATION — SUBJECT TO DOCUMENTED CAPABILITY LIMITATIONS.**

Integration lead on integrate/verified-handover, from 2bc05b4. Reviewed runtime 597295276d158af0c272758a677378f5c03f1566 and documentation-only successor ac5770c0a0f00a60b6500ec0b8e4f6b945ce2cdc. Approval covers this code and the sealed pairing below only. No production authorization, merge, shared activation, publication or downstream implementation.

## Evidence

- Original 7721325 probe exited 0, including incompatible manifest and corrupt database. Supplemental probe rejected both missing files, wrong build, origin, four model IDs, policy ID and digest. Valid reuse passed before and after restoration. Source checks file inventory, pinned hashes, ordered schema, rows and dependencies before return.
- Both inputs rejected NaN, infinities, boolean, null, string, list, complex and both range violations. All 20 calls raised before returning estimates or evidence. Four valid controls including endpoints produced positive revenue and assumption evidence.
- Three focused scenario tests and one mart regression passed. To avoid retraining, ran unchanged test bodies in temporary pytest harnesses with existing fixtures. Scenario tests used a copied dev snapshot. The mart test requires an unsealed scratch ID. V1 lacked launched_on and the sealed ID correctly triggered a checksum error instead of the test's expected unknown-ID error. A warehouse-only temporary v2 pointer produced the intended scratch case and passed. Sealed reuse was tested separately above.
- Integration command below passed 59 tests once in 2.50 s. Isolated quarantine installation passed seven tests in 5.73 s and restored its temporary pointer. Both environments passed dependency checks for 140 packages. Earlier 25/347/268 counts remain workstream records, not fresh suite results here. No statistical, generation or training reruns.
- The 58-entry inventory digest matched a3ef88e10f7e4d128d5054c1cc70c9a00acc0a3015e8127c7646a292e57cafd1. Warehouse SHA256 0f4da32705bb35c4add152f02862ed2e6a1e6b807c90da98bd5531b7480029c5. Shared active.json compared byte-identical, SHA256 5711ec09e4b11a2e99609080839b351f664625f99de871838a299a4d47650da2. Reuse [7721325 evidence](2026-12-16_independent-ml-recheck.md) for model identity, policy, calibration, ten-mart reconciliation and commercial feasibility. [Current restrictions](../ml/ML_READINESS_INDEPENDENT.md) apply.

## Verified rehearsal and isolated preview

From AgriIntel-AI with the sibling implementation checkout at ac5770c. Run without Python optimization. Keep these paths local. The rehearsal removes its own temporary installation. The separate preview uses a new directory and process-scoped environment only.

```sh
set -eu
I="$PWD"
D="$I/../AgriIntel-Data"
B=syn-interview-s42-v2.0-3a0ed2a85d
export W="$I/data/candidates/schema-v2/$B/warehouse.duckdb"
export P="$D/data/models/s42-v2-a3ef88e10f7e"
T=$(mktemp -d)
cp data/gold/active.json "$T/before"
uv pip check --python .venv/bin/python
.venv/bin/python -m pytest -q tests/contracts tests/test_artifact_integrity.py tests/test_dataset_release.py tests/ml/test_metrics.py tests/ml/test_features.py --basetemp="$T/int" --tb=short
cd "$D"
uv pip check --python .venv/bin/python
PYTHONPATH=. .venv/bin/python "$I/scripts/check_ml_reuse.py"
.venv/bin/python -m models.study.quarantine "$P" --warehouse "$W"
PYTHONPATH=. .venv/bin/python "$I/scripts/check_ml_closure.py"
R=$(mktemp -d)
mkdir -p "$R/gold/$B"
ln -s "$W" "$R/gold/$B/warehouse.duckdb"
cp -R "$P/models" "$P/marts" "$R/"
cp "$P/preview_pointer.json" "$R/gold/active.json"
AGRIINTEL_DATA_ROOT="$R" .venv/bin/python -m pipelines.gold.marts --root "$R"
AGRIINTEL_DATA_ROOT="$R" .venv/bin/python -c 'from contracts.models import Scope; from services.predictions import predict_dealer_risk; print(len(predict_dealer_risk(Scope(as_of_date="2026-10-31")).rows))'
cmp "$T/before" "$I/data/gold/active.json"
```

Expected marts-3a0ed2a85d-3dbd6594 and 120 dealer rows. End the preview by leaving its process-scoped root unused. Never copy its pointer into shared Gold.

## Handover reconciliation

Accessible via `git show ac5770c:docs/handover/CONTEXT.md` and sibling DATA_ENGINEERING_HANDOVER.md and ML_ENGINEERING_HANDOVER.md. Data approval scope and technical restrictions agree. ML and context files and the R4 session predate this decision. Their pending status and retest instructions are superseded here. Reconcile those references at consolidation. Leave the archived evidence intact.
