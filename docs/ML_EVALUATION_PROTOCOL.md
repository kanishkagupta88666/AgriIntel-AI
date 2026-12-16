# Independent ML evaluation protocol for generator 2.0

Status: prepared, no model training performed.

## Scope

Use the independently approved synthetic seeds 42, 7 and 2026. The 1a.2 and 1a.3 model artifacts are provisional and must not be paired silently with the v2 candidate.

## Readiness prerequisites

- Verify package SHA-256 lists.
- Run strict v2 validation and reconciliation on all seeds.
- Use `quoted_product_id` for historical product-level CRM features.
- Truncate every feature table at the prediction origin.
- Exclude future close estimates, stage events, finance final status and purchased product IDs from origin features.
- Preserve label-window purge and target-known-at-origin rules.

## Required comparisons

For dealer target-miss:

- Logistic regression baseline
- Chosen boosted model
- Train, validation and test prevalence
- PR-AUC, ROC-AUC, Brier score and reliability
- Precision/recall at a fixed operating policy
- Calibration by year and by split
- Seed 7 and seed 2026 out-of-sample holdouts

For demand/revenue forecast:

- Seasonal-naive baseline
- Lag-based boosted forecast
- WAPE, MAE and coverage
- One-month and three-month horizons
- Calibration of intervals

For replacement, PTx, aftermarket and win-back:

- Report only rule-based or validated-model performance.
- Abstain for unknown PTx compatibility.
- Exclude censored and unlabelled rows.
- Report sample counts and prevalence.

## Forbidden comparisons

- Do not report scratch 1a.4 scores as application performance.
- Do not tune the generator to improve ML scores.
- Do not claim real-world skill from synthetic holdouts.
- Do not merge results from seeds with different model populations.
- Do not pair v2 data with v1 model and snapshot IDs.
