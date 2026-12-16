# Independent ML gate · 16 December 2026

**NOT APPROVED** for RAG and MCP integration. All outcomes below are synthetic. No deployment, retraining, tuning or changes to the active 1a.2 snapshot. [Session and release record](sessions/2026-12-16_independent-ml-gate.md).

## Required before integration

1. Reconcile risk selection and serving. Freeze one exact preprocessor, estimator, calibrator and decision threshold, reproduce its metrics and plots and bind them to the served digest. The selected logistic C is 0.1 and the packaged C is 1.0. No prespecified practical non-inferiority margin was available. A better point estimate on inspected data cannot establish interchangeability.
2. Require a checksummed applicability card with compatible build IDs and exact dependencies. Verify card identity, allowed builds and digests before loading. The integration verifier rejects the missing list on this card. The package digest passes independently. In services/predictions.py, _models checks build equality alone and applicable accepts absent policy as not_assessed. Fail closed for this candidate. Include applicability_id in cache and mart dependencies. A mocked policy-only change produced identical QueryCache._ver values. Test invalidation through every route and bound timing histories, which currently grow beyond the payload budget.
3. Correct replacement evidence in services/opportunities.py. The served random forest is tagged synthetic_policy. Return prediction provenance with the ranker identity. Preserve the no-open-CRM distinction and do not transfer full-cohort performance to prospecting.
4. Provide a separately reachable historical-spend review queue for withheld win-back customers, with no probability or contribution leakage. Current ordering by probability then customer ID buries nulls. Retain conservative abstention pending stronger policy evidence. Test filters, limits, explanations, exports and cache together.
5. Before release reconcile the exact package with the deployed marts and service paths. Complete independent field-level reconciliation, trade ownership, brand and receiver checks, calibration by year, subgroup/horizon interval checks, and validation comparisons with predeclared practical margins. Supply a verified installation and rollback path. Re-run this gate against the corrected immutable bundle.

## Frozen candidate

Remote feat/data-engineering a41495059751efe539ab159758579bd39c4a8092 anchors code ed13e561a276523c89fdb13ef6cd57c844c543de. Package s42-v2-a292bf340d1f, SHA256SUMS digest a292bf340d1f8c0853d8c020e7671f8fe2563302c14f34d9a1d33ffc50dcfe31, 99 verified entries including PACKAGE_MANIFEST.json (3132339454ad95ad68bd71ed972cfea1b9a00054a9edde7d53e1e70f69c1ee1f).

Only syn-interview-s42-v2.0-3a0ed2a85d matches the four predictive/bundle cards. Previously inspected robustness builds syn-interview-s7-v2.0-61868c870f and syn-interview-s2026-v2.0-dffae65623 remain separate. Preview origin 2026-10-31. IDs share the suffix prefix 3a0ed2a85d.

| Component | Exact ID |
|---|---|
| Risk | risk-logistic-3a0ed2a85d-016b4891 |
| Revenue | forecast-xgboost-3a0ed2a85d-b93e9b6e |
| Demand | demand-xgboost-3a0ed2a85d-527b99d8 |
| Opportunities | opportunity-bundle-3a0ed2a85d-cfe25457 |
| Policy | applicability-envelope-3a0ed2a85d-9c3ab488 |
| Matching mart | marts-3a0ed2a85d-6ad23959 |

Use the anchored config.json, models/*/card.json, model.joblib (pre, estimator and risk Platt), opportunity models.joblib, features and backgrounds, study/*_models.joblib and study/*.json for exact schemas, transformations, calibration choices and thresholds. Opportunity serving stores calibration names and computed probabilities. The build reconstructs calibration on validation. Do not refit it on confirmation. Policy references.json records training 0.005–0.995 envelopes and validation 0.99 cutoff with assumed 0.5 floor. Risk/revenue/demand/replacement/aftermarket/PTx/conversion/win-back thresholds respectively 0.501663, 0.5, 0.5, 0.875743, 0.666667, 0.5, 0.5, 1.901450 (rounded). Frozen libraries sklearn 1.9.1, XGBoost 3.2.0, SHAP 0.51.0, NumPy 2.4.6, pandas 3.1.1, SciPy 1.17.1, DuckDB 2.0.1.

## Inspected temporal evidence and dispositions

Recomputed from saved labels and scores. AP means average precision. Repeated customer and dealer origins are not independent. No causal or public-market claims follow.

| Capability | Disposition | Evidence and limit |
|---|---|---|
| Dealer miss risk | Blocked | See paired audit below |
| Dealer retail revenue | Provisional | XGBoost, 960 rows, WAPE 22.16%, MAE $1,028,104, RMSE $1,384,805, mean prediction minus actual −$266,226, 80% interval coverage 78.44% |
| Territory by family demand | Provisional | XGBoost, 945 rows, WAPE 17.53%, MAE 3.60, RMSE 5.22, bias −1.48 units, coverage 77.78%. Sales can be supply censored |
| Dealer by family forecast | Rejected | Use aggregate demand or seasonal baseline. No dealer disaggregation claim |
| Projected shortfall | Deterministic alternative | Positive target gap in USD, MAE $469,575 |
| Expected shortfall | Provisional | Ordering only |
| Dealer review priority | Provisional | priority-2.0, human review |
| CRM conversion | Provisional | Random forest, 32,436 rows, AP 0.420, ROC 0.805 for wins |
| Parts and service | Provisional | HistGradientBoosting, 37,673 rows, AP 0.802, ROC 0.795 for parts purchases only. Separate service propensity blocked |
| Replacement | Blocked | Random forest, 70,401 rows, AP 0.421, ROC 0.843. Without same-family open quotes AP 0.106 vs 3.77% prevalence on 57,392. Without any open opportunity AP 0.084 vs 2.95% on 35,269 |
| PTx qualification | Deterministic alternative | Compatibility only, abstain on unknown, zero populated probabilities. Stored rule evidence limited to top records |
| PTx propensity | Rejected | Logistic AP 0.0084 on 415,484 rows |
| Win-back | Provisional | XGBoost AP 0.527, ROC 0.783 on 3,223. Review only, fallback blocked |
| Anomaly detection | Monitor-only | Independent comparison below |
| Voluntary trades | Provisional | 140 proposals, 140 distinct units, minimum modeled benefit $2,080.92. No automatic moves |
| Allocation review | Deterministic alternative | 697/697 supply identities equal stock plus plan |
| Price and financing | Deterministic alternative | Assumed elasticities, bounded scenarios only |
| Qualified growth | Provisional | Gross parts and replacement potential only, no uplift |
| CRM stage, dealer comparison, inventory and geographic summaries | Deterministic alternative | Snapshot summaries, no external market inference |
| Market risk and competitive intelligence | Blocked | Later public evidence and S5 consumer checks |
| Next-best action | Blocked | Later playbook, retrieval and application approval |

### Risk and financial ranking

2,280 train, 1,200 validation, 960 test, 480 purged, 240 immature, 120 inference. Suite exercises chronological boundaries, truncation, quoted products, final-state exclusion, close estimates, launch chronology and retaining legacy units with unknown identity. These are fixture checks, not a proof for every panel.

960 joined rows, 427 misses. Maximum absolute probability change 0.23418. Confusion order TN, FP, FN, TP.

| Artifact | Threshold | AP / ROC | Brier / log loss | Confusion | Accuracy / balanced | Precision / recall / F1 |
|---|---|---|---|---|---|---|
| Study | 0.415005 | .72771 / .76075 | .20042 / .58096 | 269 264 76 351 | .6458 / .6634 | .5707 / .8220 / .6737 |
| Packaged | 0.4779 | .73534 / .76982 | .19640 / .57349 | 341 192 107 320 | .6885 / .6946 | .6250 / .7494 / .6816 |

Packaged AP 95% percentile interval .660–.801 (1,000 dealer-cluster resamples, RNG 12), ten equal-width bin ECE .0608. Monthly probability ranking P@10 73/80, recall 73/427, lift 2.05, mean NDCG@10 .918, full MAP .761. Study hits 72/80. Risk contribution maximum absolute margin error 1.07e−14 over 5,280 rows.

Nonoverlapping origins Dec 2025, Mar and Jun 2026, 120 dealers each. Top ten share of all actual shortfall respectively 34.2/36.5/40.4% expected, 34.2/36.5/38.3% projected, 35.2/37.3/36.0% probability, 43.8/46.7/54.7% oracle. Uniform random expectation 8.33%. Divide each share by the corresponding oracle share for oracle-normalized capture. No summing overlapping dollars. All 120 dealers returned in descending risk-score order, queue exposes urgency and coverage separately.

## Independent synthetic confirmation

Reused six validated interview manifests, all 156 table hashes matched. Base configs differ from approved configuration only by seed. Paired stress builds add injections. Private IDs and labels stay outside Git. These draws are now inspected. Before scoring, fixed both development cutoffs, required budget compliance, and required consistently worse flagged AP to support withholding. No numerical minimum precision or recall in the protocol, so no promotion.

Win-back eligibility requires 12 quiet months and at least 1.5 times the usual gap. 444/1,843 withheld, 21.62% of 36-month spend. No score, probability or stored explanation for those 444. One direct explanation correctly refused. Development flagged validation numbered only 40. Frozen raw-score AP on mature test rows follows.

| Draw | Flagged n / AP | Other n / AP | Withheld now |
|---|---|---|---|
| A | 393 / .627 | 2,865 / .556 | 461/1,810 |
| B | 429 / .208 | 2,878 / .559 | 497/1,891 |
| C | 348 / .424 | 2,850 / .586 | 432/1,816 |

The pattern reversed on A. AP varies with prevalence and does not measure the effect of outreach.

S7 used absolute peer-share z, trailing 12 months, strict greater-than, July 2023 onward, same dealer 1–3 months before injected demand. Each draw spans 40 network months and 120 dealers. Seven of nine events detected, each two months early. No duplicate matches. Top three absolute scores per draw caught two events each.

| Budget per network month | Cutoff | Alerts A/B/C | Precision | Recall | F1 | False alerts | Actual rate |
|---|---|---|---|---|---|---|---|
| 0.25 | 3.868944 | 10/15/7 | 7/32 | 7/9 | .341 | 25 | .267 |
| 0.50 | 3.396232 | 21/25/15 | 7/61 | 7/9 | .200 | 54 | .508 |

False alerts per dealer-month are 25/14,400 and 54/14,400. Events found A/B/C were 3/2/2 at both settings. No new operating point selected. S1–4 and S6–8 structural results remain separate from detector performance. S5 awaits downstream public-data consumers.
