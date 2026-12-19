# P0.3 frozen candidate review · 16 December 2026

> **Historical record.** The NOT APPROVED status below was replaced by approval with limits at `d25be7d`. See the [decision](ML_READINESS_INDEPENDENT.md). Current state: [final handover](../handover/FINAL_PROJECT_HANDOVER.md).

**NOT APPROVED.** Synthetic build `syn-interview-s42-v2.0-3a0ed2a85d` only. This record supersedes study recommendations and performance claims for serving. The original study and independent review at b458d09 remain historical records. No public evidence, private confirmation labels, new datasets, activation or outreach. Previously inspected tests are descriptive.

## Blocker matrix

The artifact keys below resolve to exact IDs. The committed `config/candidate_integrity.json` binds every model, input schema card, policy file, score and warehouse to its SHA256. The outer anchor in `artifacts/evaluation/ml/v2/remediation_digest.json` also binds marts, evidence and preview metadata. Regression names refer to `tests/services/test_candidate_gate.py`. Replay checks run in `models/study/replay.py`.

| Key | Artifact ID |
|---|---|
| R | risk-logistic-3a0ed2a85d-016b4891 |
| F | forecast-xgboost-3a0ed2a85d-b93e9b6e |
| D | demand-xgboost-3a0ed2a85d-527b99d8 |
| O | opportunity-bundle-3a0ed2a85d-35f6b5a47207-review |
| P | applicability-envelope-3a0ed2a85d-896e547f72f0 |
| M | marts-3a0ed2a85d-3dbd6594 |

| Independent finding | Change and regression | Measured result | Remaining limit |
|---|---|---|---|
| Risk identity R | Freeze serialized preprocessing, logistic C=1, Platt and threshold 0.4779. Replay forecasts and test_frozen_scores | 5,280 probabilities and contribution vectors matched. Maximum additive error 8.44e-15 | Validation reused for calibration and threshold |
| Other identities F D O | Replay stored forecast inputs and opportunity panels. Persist Platt coefficients with fitted rankers. test_frozen_scores | 5,280 revenue and 4,935 demand rows matched. Replacement 36,115, CRM 10,068, parts 12,686 and win-back 1,399 available probabilities matched within 1e-10 | PTx compatibility only. Service propensity unsupported |
| Missing compatibility P | Pin exact build, cards, reference and dependency hashes before reads. test_fail_closed | Absent, altered, wrong build and wrong dependency rejected. All five directories passed b458d09 verifier | New versions require a reviewed pin |
| Cache and marts P M | Include ID and policy checksum. test_version_and_budget and test_release | 512 samples per timing history. Policy-only changes blocked warm calls and mart reuse | Single-process immutable storage. Export means serialized ToolResult |
| Replacement O | Prediction evidence, explicit ranker and three CRM filters. Replay prospects and test_release | Validation no-open AP 0.081. Zero replacement rows in growth | Review only. No uplift inference |
| Withheld win-back P O | historical_review orders by descending 36-month spend then customer ID. test_release and test_frozen_scores | 444 withheld, dealer filter and limit passed, no likelihood or contribution in review export, explanation refused | Conservative abstention retained. Independent pattern reversed on draw A |
| Anomalies O | Preserve detector and monitor-only warning. test_release exercises listing. Independent results carried from b458d09 | 7/9 detected at both budgets. 32/120 = 0.267 vs 0.25 and 61/120 = 0.508 vs 0.50 alerts per network month. Excess 2 and 1 alerts. Draw B exceeded by 5 at each budget | 25 and 54 false alerts. No threshold tuning or automatic action |
| Reconciliation M O | Rebuild policy-adjusted marts and compare every field in test_release. Replay operating frames | Ten tables matched. 2,525 parts growth rows and 697 allocations reproduced. 140 moves with zero duplicate, ownership, brand, receiver, donor or benefit violations | Same implementation rebuild, independent business audit pending. Transfer economics assumed |
| Release P M | quarantine rehearsal verifies outer anchor and isolated pointer restore | See session record | No production switch tested or authorized |

## Validation decisions and inspected results

Risk retention required AP within 0.01 and monthly Precision@10 within 0.05 of the study logistic. These practical margins were set for this remediation after historical tests had been inspected. Validation AP 0.82944 vs 0.82223 and Precision@10 0.94 vs 0.96 passed. Inspected test AP 0.73534, ROC AUC 0.76982, Brier 0.19640, log loss 0.57349 and TN/FP/FN/TP 341/192/107/320. See package evidence/risk.html for frozen curves and contributions. Calibration is imperfect. In 2025 mean risk was 0.593 vs observed 0.433 on 120 rows.

For forecasts a one percentage point absolute validation WAPE gap is a retrospective practical check only. Revenue depth 3 scored 0.21513 vs study 0.213 and demand Poisson depth 3 scored 0.15805 vs study Tweedie 0.162. Both beat seasonal naive (0.32821 and 0.22236). Inspected WAPE was 22.28% and 17.04%. Nominal 80% coverage reached 78.75% and 75.03%. See evidence/forecast.json for territory by size over three months and territory by family by monthly horizon. Small cells and supply censoring limit interpretation. Expected shortfall remains provisional for ordering.

Replacement validation uses customer-family rows, with one review per customer per origin at capacity 100, highest score first and deterministic ID ties. Coverage is the fraction of all candidate rows retained. Lift uses cohort prevalence. A no-family customer may have another open opportunity. Use list_scores with kind replacement and population all, no_family or no_open. Deduplicate before outreach review. Parts growth requires ok or drift, the frozen probability gate, one row per customer and trailing parts spend divided by four as an assumed value.

| Population | Rows | Coverage | Prevalence | AP model / age-hours | P@100 model / rule | Model lift |
|---|---:|---:|---:|---:|---:|---:|
| All | 101798 | 100% | 8.66% | .400 / .327 | .800 / .787 | 9.24 |
| No same-family quote | 83049 | 81.58% | 3.62% | .096 / .036 | .203 / .040 | 5.61 |
| No open opportunity | 50873 | 49.97% | 2.87% | .081 / .030 | .210 / .027 | 7.31 |

Prospect precision near one in five supports limited review. Inspected no-open AP was .084 and P@100 .145. See evidence/checks.json for both periods, cohort baselines, exact ranker digest, yearly observed and predicted rates and Brier scores. No ranking measures the effect of contacting a customer.

## Isolated installation and rollback

Use the pinned checkout and project venv. Set P to the local corrected package and W to the existing approved S42 warehouse file. Run from the repository root.

```sh
.venv/bin/python -m models.study.quarantine "$P" --warehouse "$W"
```

This verifies the complete inventory, installs models and marts in a temporary root, links the read-only warehouse, verifies its digest, backs up a warehouse-only preview pointer, atomically installs the candidate pointer there and runs the release tests. The finally block restores and byte-checks the backup before cleanup. A failed check blocks handover. Keep the shared pointer unchanged. No production installation is implied.
