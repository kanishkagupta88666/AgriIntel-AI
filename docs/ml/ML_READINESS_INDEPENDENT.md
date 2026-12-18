# P0.3 final independent decision · 16 December 2026

**APPROVED FOR RAG AND MCP INTEGRATION — SUBJECT TO DOCUMENTED CAPABILITY LIMITATIONS.**

Runtime 5972952, documentation ac5770c, package `s42-v2-a3ef88e10f7e`, build `syn-interview-s42-v2.0-3a0ed2a85d`. The two blockers at 7721325 passed independent regression. Valid marts were reusable and incompatible contents rejected. Invalid scenarios raised before producing estimates. [Commands, results and isolated installation](../sessions/2026-12-16_independent-ml-closure.md). Production, activation and publication require separate owner authorization.

The capability table below remains binding with one update. Pricing and financing are now permitted as bounded assumption-based scenarios only. Preserve provisional forecast intervals and bias warnings, calibrated risk for review, expected shortfall for ordering, projected shortfall as the monetary estimate, replacement review only, parts-only growth, compatibility-only PTx, conservative win-back withholding with historical review, monitor-only S7 and dealer consent for voluntary trades. Unsupported predictions stay unavailable. All evidence is synthetic.

## Historical decision at 7721325 and retained evidence


**NOT APPROVED** for RAG and MCP integration. Reviewed d2067d1, package `s42-v2-a3ef88e10f7e`, against b458d09. Two implementation blockers remain. The supplied package itself passed integrity and content checks. All performance evidence is synthetic and previously inspected. [Verification record and regression command](../sessions/2026-12-16_independent-ml-recheck.md).

## Required corrections

1. **Existing mart reuse bypasses verification.** In `pipelines/gold/marts.py:build`, an existing directory is returned after checking upstream artifacts only. In an isolated installation, a manifest naming another build and no model dependencies was accepted. Restoring the manifest and independently corrupting the database also returned the same path. Bind both files to trusted digests and verify build, as-of, mart ID, models and policy before reuse. Reject missing or mismatched contents. Keep the sealed candidate immutable.
2. **Scenario inputs fail open.** At the service boundary either price or rate set to NaN passes the absolute-value bounds in `models/operations.py:scenario`. Aggregation returned zero combine units and revenue against 83.24 base units and $6,628,178.92 base revenue. Reject nonfinite values before computation and return no estimates or evidence. Cover both inputs, infinities, bound endpoints and ordinary in-range controls.

Re-run the two negative probes, positive rehearsal and relevant suites against a new code checkpoint. No new model search, dataset generation or confirmation draw is indicated for these defects.

## Artifact and statistical reconciliation

Only build `syn-interview-s42-v2.0-3a0ed2a85d` qualifies. Origin 2026-10-31. Exact IDs and full digests are in the implementation pin and outer manifest. Risk, revenue and demand joblibs are byte-identical to the previous package. The opportunity bundle now stores calibrators. Old and new raw classifier predictions differed by at most 2.23e-16 on saved inputs. Anomalies and win-back tables were unchanged. No predictive change called for fresh confirmation. No private labels or new stress experiments.

- **Risk.** Median imputation with indicators, standard scaling, one-hot categories, logistic C=1.0, Platt slope 0.7670360418, intercept −0.4660026826. Independent validation refit of Platt and F1 search over four-decimal thresholds reproduced 0.4779. Maximum difference across 5,280 stored probabilities was zero. The service rounds to four decimals after policy. The sole withheld row has no mart probability. Inspected test AP .73534, ROC .76982, Brier .19640, log loss .57349. The earlier packaged top-ten and shortfall results below still apply.
- **Comparator correction.** On 1,200 validation rows the retained AP was .82943615 and monthly P@10 was 94/100. The actual saved C=.1 study model and its study JSON give .82224412 and 96/100. The cited .82223095 belongs to a different C=.1 training grid entry. The replay guard used that grid number. Both comparisons clear the .01 AP and .05 precision shortfall allowances. Paired dealer bootstrap AP difference 95% percentile interval −.00232 to .01677 (1,000 draws, RNG 46). The allowances were chosen after inspection of historical tests. They support practical retention, without establishing superiority.
- **Forecasts.** Zero maximum replay error for 5,280 revenue and 4,935 demand forecasts. The served objectives are reg:absoluteerror and count:poisson. Historical study tables headed Tweedie describe a separate comparison. The previous independent report used those study forecasts and is superseded for both tasks. Validation WAPE .21513 vs .213 study and .15805 vs .162 study, within retrospective .01 allowances and below seasonal .32821 and .22236. Inspected revenue n=960, WAPE 22.28%, MAE $1,033,459, bias −$287,062. Coverage 78.75% overall, 91.67/77.93/75.23% large/medium/small. Demand n=945, WAPE 17.04%, MAE 3.50, bias −1.28. Demand coverage 75.03%. Nominal 80% intervals under-cover. Sales may be supply constrained.

| Demand subgroup | Rows / actual units | WAPE | MAE / signed bias | Coverage |
|---|---:|---:|---:|---:|
| Month 1 | 350 / 7103 | 17.06% | 3.46 / −1.34 | 74.86% |
| Month 2 | 315 / 6463 | 16.45% | 3.38 / −1.05 | 74.92% |
| Month 3 | 280 / 5835 | 17.67% | 3.68 / −1.47 | 75.36% |
| Combine | 135 / 771 | 34.00% | 1.94 / −.35 | 80.00% |
| Hay/forage | 135 / 2290 | 19.77% | 3.35 / −1.30 | 77.04% |
| High HP 4WD | 135 / 834 | 33.76% | 2.09 / +.26 | 77.78% |
| Planter | 135 / 1711 | 20.87% | 2.64 / −1.09 | 77.78% |
| Row crop | 135 / 3427 | 17.23% | 4.37 / −1.39 | 67.41% |
| Sprayer | 135 / 1685 | 22.23% | 2.77 / −.99 | 73.33% |
| Utility compact | 135 / 8683 | 11.37% | 7.31 / −4.12 | 71.85% |

Inspected calibration by origin year. Cells give n, predicted / observed, Brier. Repeated origins are dependent. Win-back here is retrospective before withholding.

| Task | 2025 | 2026 |
|---|---|---|
| Risk | 120, .593 / .433, .219 | 840, .493 / .446, .193 |
| Replacement | 34985, .082 / .093, .069 | 35416, .092 / .089, .062 |
| Parts | 12492, .512 / .539, .182 | 25181, .512 / .503, .186 |
| CRM wins | 9707, .138 / .133, .093 | 22729, .160 / .140, .103 |
| Win-back | 1568, .269 / .274, .165 | 1655, .270 / .241, .147 |

Risk deciles, 96 rows each, predicted/observed ascending: .107/.073, .236/.229, .326/.260, .401/.281, .470/.406, .537/.479, .607/.562, .684/.542, .779/.719, .908/.896. Overprediction limits use to review.

## Replacement populations

Independent scoring of the development panel. AP and prevalence use customer-family rows. Precision takes the highest score per customer and origin before cutting at 100. Three validation and two inspected test origins. Lift divides precision by row prevalence.

| Population | Validation n / prevalence / AP / precision / lift | Inspected test n / prevalence / AP / precision / lift |
|---|---|---|
| All | 101798 / .0866 / .4001 / .800 / 9.24 | 70401 / .0911 / .4212 / .840 / 9.22 |
| No same-family quote | 83049 / .0362 / .0959 / .203 / 5.61 | 57392 / .0377 / .1056 / .245 / 6.49 |
| No open opportunity | 50873 / .0287 / .0809 / .210 / 7.31 | 35269 / .0295 / .0839 / .145 / 4.92 |

The service returns family rows. First 100 rows represented 95, 99 and 99 unique customers respectively. Do not promise 100 unique reviews from limit=100. Random-forest prediction provenance verified. No replacement in qualified growth.

## Final capability dispositions

| Capability | Permitted interpretation after gate correction |
|---|---|
| Dealer miss, retail revenue, territory-family demand | Provisional review and planning only, with the calibration and coverage limits above |
| Dealer-family predictive forecast | Rejected. Sales-share allocation is a planning assumption |
| Projected shortfall | Deterministic positive target gap in USD |
| Expected shortfall and priority-2.0 | Provisional ordering only. Preserve gate, urgency and actionability |
| CRM conversion, parts | Review rankings for wins and parts purchases only. Separate service propensity unsupported |
| Replacement | Review-only across three populations. No uplift claim |
| PTx | Compatibility only, unknown abstains. Predictive method rejected |
| Win-back | Conservative withholding retained. Historical value review for withheld customers. Other likelihoods exploratory only. Confirmation direction reversed on A |
| Anomaly/S7 | Monitor-only. Previously 7/9 at both settings, 32 and 61 alerts vs budgets 30 and 60. No automated action |
| Qualified growth | 2,525 unique parts records only. Gross assumed potential |
| Trades | 140 voluntary proposals only. Both dealers' consent and human approval required |
| Allocation | 697 deterministic reviews within trailing-sales scope |
| Scenario pricing and financing | R5 verified finite bounds. Assumed elasticities only |
| Dealer comparison, CRM stages, inventory, geography | Descriptive synthetic summaries only |
| Public market and competitive analysis, S5, RAG/MCP, playbook, next-best action and app workflows | Separate later acceptance. No authorization to start or deploy |

## Historical checkpoint b458d09

The remainder records the previous package and its then-open findings. The re-verification above controls current dispositions.

# Independent ML gate · 16 December 2026

**NOT APPROVED** for RAG and MCP integration. All outcomes below are synthetic. No deployment, retraining, tuning or changes to the active 1a.2 snapshot. [Session and release record](../sessions/2026-12-16_independent-ml-gate.md).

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
