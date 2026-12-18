# P0.3-R3 · 16 December 2026 · integration lead · integrate/verified-handover

**NOT APPROVED.** [Decision, corrected metrics and limits](../ml/ML_READINESS_INDEPENDENT.md). Reviewed d2067d163e2c066a04972cbc3b131ad3d8e2fe58 against b458d09. No model development, public evidence, private confirmation access, publication or activation.

## Identity and installation

Implementation anchor eb6af9fe048392cf38f1e289692030d12e19b232. Local package s42-v2-a3ef88e10f7e. SHA256SUMS a3ef88e10f7e4d128d5054c1cc70c9a00acc0a3015e8127c7646a292e57cafd1 matched all 58 entries. All 50 pinned hashes including warehouse 0f4da32705bb35c4add152f02862ed2e6a1e6b807c90da98bd5531b7480029c5 matched. Checked policy reference, recomputed schema digest, all four dependency checksums and five internal checksum lists. Old package a292bf340d1f verified before comparison. Shared 1a.2 active.json unchanged by byte comparison, SHA256 5711ec09e4b11a2e99609080839b351f664625f99de871838a299a4d47650da2.

Same risk, forecast and demand IDs as b458d09. Opportunity opportunity-bundle-3a0ed2a85d-35f6b5a47207-review, applicability-envelope-3a0ed2a85d-896e547f72f0, policy SHA256 7c3894bf43385def8be84e688a2d2966e70c826598ece9ae71ea0e988df52623, marts-3a0ed2a85d-3dbd6594.

From integration, with sibling implementation worktree pinned to d2067d1, the last command intentionally exits nonzero on the two defects. It mutates only temporary copies.

```sh
I="$PWD"
D="$I/../AgriIntel-Data"
export P="$D/data/models/s42-v2-a3ef88e10f7e"
export W="$I/data/candidates/schema-v2/syn-interview-s42-v2.0-3a0ed2a85d/warehouse.duckdb"
uv pip check --python .venv/bin/python
.venv/bin/python -m pytest -q
for d in "$P"/models/*; do .venv/bin/python scripts/verify_artifact_integrity.py --kind model --root "$d"; done
cd "$D"
uv pip check --python .venv/bin/python
.venv/bin/python -m models.study.quarantine "$P" --warehouse "$W"
PYTHONPATH=. .venv/bin/python "$I/scripts/check_ml_reuse.py"
```

Integration 268 passed, four skips in 38.49s. Both environments 140 compatible packages. Isolated installation seven targeted passes in 6.93s, rollback restored the temporary pointer. Negative probes accepted both NaN inputs and both damaged mart files. This prevents release despite positive tests.

## Independent checks

Separate scratch calculations used serialized estimators, raw development panels, stored predictions and independent SQL over read-only Gold and mart databases. No training except reproducing the validation-only Platt coefficients. The original risk study AP correction and current forecast objective are recorded in the decision. The historical comparison tables remain archival.

- Six warm routes including prediction, demand, replacement, growth, withheld explanation and review export rejected missing policy IDs, wrong build, model, policy version and checksum, absent or altered policy and schema cards. Invalid input was rejected before lookup. This does not demonstrate eviction on a successful rotation to a second trusted version. The suite checked both version fields and 512-entry timing bounds.
- All 444 withheld IDs matched serialized descending spend order with ascending ID ties. 384 repeated spend values after the first occurrences. No raw scores or stored explanations for this set. Dealer filter, limit, withheld explanation refusal and export checks passed. Abstention remains conservative.
- Independent full joins checked dealer-month units, dollars, discounts, targets and attainment, family demand history, inventory ages and expiry, fleet ownership and service history, CRM latest stage and open state, financing counts and means, customer units, parts and open opportunities, risk and revenue policy substitution, demand forecasts and actions, and parts eligibility, value and expected value. Zero discrepancies in those invariants across ten marts. The separate implementation rehearsal compared every field against a rebuild.
- Stock at the latest snapshot, 12-month territory-family sales shares, three-month horizon totals and prorated allocation windows reconciled 697 supply and gap records. Four stocked dealer-family pairs without trailing share are outside that review. No planned pair with positive units was omitted. Trade checks used donor inventory over 180 days, launch, distinct owners and recipients, brand rights, rounded surplus and shortfall, latest dealer cost, median family margin, assumed 120/450 miles, dealer transport rates and quarterly carry at 8% annual. All 140 unique units passed. No receiver was already covered by planned plus on-hand supply. Minimum assumed benefit $2,080.92. Double-precision SQL versus float forecast aggregation differed by at most 4.82e-7 units and $0.004662. No status changes. Consent and human approval remain mandatory.

No release or activation instructions issued. Next checkpoint requires fail-closed mart reuse and scenario validation, followed by independent regression.
