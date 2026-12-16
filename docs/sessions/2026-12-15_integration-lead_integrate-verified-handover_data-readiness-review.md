# 2026-12-15 · Independent data-readiness gate

Session ID: independent data readiness gate
Agent: Copilot integration lead
Branch: `integrate/verified-handover`
Candidate: generator commit `532f7fd`, generator `1a.4`

## Objective

Independently reproduce and review the candidate interview dataset. Do not approve publication while mandatory structural or realism requirements remain blocked.

## Implementation changes

No generator, validator threshold or model was changed. This session adds local agent instructions and records the independent gate result.

## Independent verification

- Clean worktree test: `242 passed, 4 skipped` on generator commit `532f7fd`.
- Independent interview builds:
  - seed 42: `syn-interview-s42-v1a.4-242b51db2f`, 2,061,960 rows, 15.759 MB Parquet, 8.69 s, 815.9 MB peak.
  - seed 7: `syn-interview-s7-v1a.4-fdf3af744b`, 2,088,600 rows, 15.742 MB Parquet, 9.23 s, 806.6 MB peak.
  - seed 2026: `syn-interview-s2026-v1a.4-54a80dc4fb`, 2,068,191 rows, 15.764 MB Parquet, 9.33 s, 822.3 MB peak.
- Unchanged validator: `208 pass, 0 fail, 0 warn, 2 skip` on each seed.
- Independent reconciliation: `passed: true` for every seed.
- Targeted independent-validation suite: `21 passed`.
- Temporal/leakage suite: `48 passed, 198 deselected`.
- Robustness builds S1, S2, S3 and S8: validator and reconciliation passed for all four dev builds.

## Structural findings

Direct SQL and Parquet checks found no empty strings in 19 tables, no duplicate retail serials and no missing CRM product IDs. Seed-42 historical wholesale was `$379,981,686.92` and in-period retail was `$10,700,487,557.77`.

The 1a.4 CRM remains missing `expected_close_on` and an original-quoted-product column. Linked retail rows numbered 42,132; no product switch is distinguishable because the opportunity product is overwritten by the sold unit context. The macro table has 28 rows after 2026-10-31 in its raw storage, while the temporal truncation function hides all of them at the 2026-10-31 origin.

## Commercial and model findings

Three-seed CRM profile:
- Lost/won/still-open share: approximately 66.6% / 26.9% / 6.4%.
- Median won/lost cycle: 74 / 134 days.
- 26.1% to 27.7% of opportunities remain open over 180 days at history end.
- 68.5% to 69.2% of next-quarter sales are already in open pipeline at quarter ends.

This is a synthetic pipeline design, not an external commercial benchmark. Independent label audit on 1a.4 found miss rates of 44.17%, 42.40% and 51.04% in the test windows for seeds 42, 7 and 2026. The test split is balanced enough to train, but the 78.6%, 79.8% and 77.1% training miss rates confirm strong split shift.

## Blockers and publication decision

Do **not** publish or activate the 1a.4 candidate. Mandatory gaps remain open: G-01, G-03, G-04, G-06, G-07, G-09, G-15, G-17 and G-23. G-05 also remains semantically incomplete until expected-close revisions and quoted/purchased product are represented. Controlled missingness, final public-point-in-time metadata, competitive documents, 136-question end-to-end verification and the remaining robustness scenarios are incomplete.

Robustness S1, S2 and S8 need interpreted pass criteria beyond structural validity. S2 cannot verify financing sensitivity without G-06; S8 must be paired with explicit month-supply behavior.
