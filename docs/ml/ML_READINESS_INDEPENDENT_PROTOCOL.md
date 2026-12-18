# Independent P0.3 ML readiness protocol

Status: prepared; ML Readiness Gate not approved.

## Required acceptance domains

1. **Temporal correctness**
   - Every feature uses only observations visible at the origin.
   - Every label uses a complete horizon window.
   - Crossing-window origins are purged.
   - `quoted_product_id` is used for pipeline/product features.
   - Final financing status is never used as origin information.
   - Product launch availability excludes prelaunch units and opportunities.

2. **Risk model**
   - Logistic remains or is displaced on validation PR-AUC with a paired cluster bootstrap.
   - Test PR-AUC/ROC-AUC/Brier/reliability are reported once.
   - Precision at 10 and recall/lift denominators are explicit.
   - Calibration is validated by decile and by year.
   - SHAP additivity and signed local contributions are verified.

3. **Revenue demand forecast**
   - Seasonal naive and trailing baselines are identical in scope and horizon.
   - WAPE, MAE and bias use pooled and per-horizon/family denominators.
   - 80% interval coverage is measured on test and by horizon/family.
   - Stock-outs and censored demand are limitations, not hidden zeros.

4. **Opportunity tasks**
   - Replacement, aftermarket, PTx and conversion use their own split windows and denominators.
   - PTx unknown compatibility abstains.
   - Win-back is rule-based unless an independent validation gate is met.
   - Precision, recall, lift and positive ranks are reported at fixed K.

5. **Ranking**
   - Ranking captures share of test shortfall with an explicit eligible-denominator definition.
   - Random, projected-shortfall, probability and commercial-rule baselines are reproduced independently.
   - No commercial weight is described as learned or causal.

6. **Optimization**
   - Recheck unit ownership, receiver shortfall, brand compatibility, unit uniqueness and positive benefit.
   - Allocation supply equals stock plus planned allocation.
   - Scenario limits and assumptions are fail-closed and labelled.

7. **Artifacts**
   - Dataset, model, package and compatibility manifests are checksummed.
   - No card/model ID can name a build outside `compatible_data_build_ids`.
   - Evaluation evidence is immutable and independently reproducible.

## Product-launch defect

Independent seed counts show 33,082 / 33,153 / 33,395 fleet units manufactured before `launched_on`, affecting 150 products in each seed. Owned-before-launch intervals are 31,384 / 31,453 / 31,680.

This is a **documented data limitation plus required feature safeguard**:

- Preserve the original approved candidate files.
- Exclude the unit from ownership/fleet feature builders before `launched_on`.
- Exclude prelaunch quotations and opportunities.
- Never use a product's eventual sale to expose a future launch to an earlier origin.
- A separately versioned data repair requires a new independent gate if Claude changes the candidate build.

## S5 and S7

S5 missing-public-observation behavior is an implementation acceptance test, not an evidence pass. S7 is open until an anomaly detector exceeds predeclared recall/precision and false-alert criteria on sealed held-out scenarios.
