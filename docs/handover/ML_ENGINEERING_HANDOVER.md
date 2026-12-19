# ML engineering handover · P0.3 · 16 December 2026

> **Historical record.** Independent approval, with limits, followed at `d25be7d`. See [the decision](../ml/ML_READINESS_INDEPENDENT.md). Current state: [final handover](FINAL_PROJECT_HANDOVER.md).

**Independent approval remains outstanding.** The last decision at integration commit `7721325` rejected existing mart reuse and nonfinite scenarios. The code corrections at `5972952` passed the original regression command. The disposition below is a ceiling on use during review. Nothing is live. All measurements use synthetic data and previously inspected windows. No estimates describe AGCO, causal intervention effects or public market performance.

## Which evidence to use

Use [the session](../sessions/2026-12-16_data_ml_consolidation.md) to reproduce verification. The immutable package contains `evidence/forecast.json`, `evidence/risk.html`, `evidence/checks.json`, five model directories and ten marts. Integration's `git show 7721325:docs/ml/ML_READINESS_INDEPENDENT.md` supersedes the older [study](../ml/ML_EVALUATION_REPORT.md) and [selection report](../ml/MODEL_SELECTION_REPORT.md). Historical model cards describe experiments. The frozen card.json files, estimators and independent replay define serving. Do not copy the study's C=.1 or Tweedie results onto these IDs.

| Component | Exact ID |
|---|---|
| Data | syn-interview-s42-v2.0-3a0ed2a85d |
| Risk | risk-logistic-3a0ed2a85d-016b4891 |
| Revenue | forecast-xgboost-3a0ed2a85d-b93e9b6e |
| Demand | demand-xgboost-3a0ed2a85d-527b99d8 |
| Opportunities | opportunity-bundle-3a0ed2a85d-35f6b5a47207-review |
| Policy | applicability-envelope-3a0ed2a85d-896e547f72f0 |
| Mart | marts-3a0ed2a85d-3dbd6594 |
| Candidate | s42-v2-a3ef88e10f7e |

The core and operations landed in `7416517` and `8f46391`. Study and marts followed in `6e9a8f8` and `28ed8f8`. The previously reviewed package s42-v2-a292bf340d1f at `a414950` failed `b458d09`. Corrections `eb6af9f` and anchor `d2067d1` retained the predictors and stored opportunity calibration parameters. The current changes affect validation code only. Use that same sealed package with the corrected code.

## Panels and model selection

Features stop at month end. The first following day through horizon end must lie entirely in 2022–24 training, 2025 validation or Jan–Oct 2026 test. Exclude crossing windows. Immature outcomes have no label. October 31, 2026 is inference. Dealer and demand origins are monthly. Opportunity panels use quarter ends from December 2022 plus the final origin. Repeated entities and overlapping windows invalidate independent-row interpretations. Counts below are study or served panel rows, distinct from monthly data-readiness counts.

| Business question and event | Train / validation / test | Features available at origin |
|---|---:|---|
| Dealer misses the next three complete months' retail target | 2280 / 1200 / 960 | Revenue and unit lags, attainment, seasonal comparison, pipeline due, conversion, stock aging, floorplan, parts, labor, activity, offers, allocations and dealer characteristics |
| Dealer retail USD for the same window | 2280 / 1200 / 960 | Ratios to max(trailing 12-month revenue / 4, $1), trend, attainment, territory, size and season |
| Territory × family units in each of months +1, +2, +3 | 2415 / 1155 / 945 | Sales lags, rolling means, last-year month, pipeline, planned targets, allocation, launched products and horizon |
| Open CRM opportunity won within three months | 95487 / 41515 / 32436 | Stage, time in stage, opportunity age, quoted product and value, activity, demo and financing |
| Owning customer buys positive-net parts within three months | 95262 / 49240 / 37673 | Fleet, service, prior parts spend and recency, visits and engagement |
| Customer buys same owned family within six months | 222423 / 101798 / 70401 | Family fleet size, oldest/newest age, known hours, prior buying, CRM quote counts |
| Eligible unit receives compatible upgrade within three months | 48548 / 520752 / 415484 | Compatibility, prior upgrades, popularity, age, hours and acreage. Training retained 5% of negatives |
| Inactive customer resumes retail, service or parts within six months | 3317 / 3962 / 3223 | Silence relative to median gap, visits, tenure, 36-month spend and customer history |

Risk additionally has 480 purged, 240 immature and 120 inference rows. Demand has 210, 105 and 105 respectively. See `models/study/tasks.py`, `models/opportunities.py`, `pipelines/features/` and `validation/leakage.py`. A quoted product can differ from the eventual sale. Exclude final statuses and future product identities.

The comparison harness in `models/study/classify.py` compared prevalence and task rules with logistic, single tree, random forest, histogram boosting and XGBoost. Time folds capped at 40k rows and final fitting at 200k. Validation average precision (AP), paired cluster comparisons and review capacity guided simplicity. Raw, Platt and isotonic calibration were compared on validation. Separate forecast experiments used seasonal naive, trailing/history averages, exponential smoothing, forest, histogram boosting, GLMs and boosted trees. WAPE divides summed absolute error by summed actuals. SARIMA, survival methods and LightGBM were not run. See the study’s Methods not run section for limitations.

## Frozen predictive results

**Dealer risk.** Median imputation with missing indicators, scaling and one-hot encoding feed lbfgs logistic C=1. Platt probability is sigmoid(0.7670360418 × margin − 0.4660026826). The validation F1 threshold is 0.4779. The retained simple model beat the trailing attainment rule (validation AP .639). Independent replay matched all 5,280 probabilities. Validation AP .829436 vs .822244 for the serialized study logistic, P@10 .94 vs .96. The .822231 grid comparison in the older guard is a different C=.1 fit. Both satisfy .01 AP and .05 precision shortfall tolerances chosen after historical tests were seen. Paired dealer bootstrap difference interval −.00232 to .01677 gives no superiority claim.

Inspected AP .73534, ROC AUC .76982, Brier .19640, log loss .57349. TN/FP/FN/TP 341/192/107/320. Monthly top ten captured 73 of 427 misses in 80 slots. By origin year predicted vs observed was .593 vs .433 in 2025 (120), .493 vs .446 in 2026 (840). Preserve overprediction warnings. Review only.

**Revenue and demand.** Both replayed with zero maximum error. The pooled methods improved on seasonal naive. Study comparisons were within a retrospective one-point validation WAPE tolerance. They are distinct estimators.

| Target | Actual XGBoost parameters | Validation WAPE vs seasonal | Inspected WAPE / MAE / signed bias / 80% coverage |
|---|---|---|---|
| Three-month revenue | reg:absoluteerror, depth 3, child weight 1, learning rate .05, best iteration 188 of 500 configured (zero based) | .21513 vs .32821 | 22.28% / $1,033,459 / −$287,062 / 78.75% |
| Monthly demand | count:poisson, depth 3, child weight 5, learning rate .03, best iteration 354 of 600 configured | .15805 vs .22236 | 17.04% / 3.50 units / −1.28 / 75.03% |

Empirical validation residual intervals under-cover. Revenue coverage large/medium/small was 91.67/77.93/75.23%. Demand months 1/2/3 had 350/315/280 rows, WAPE 17.06/16.45/17.67%, coverage 74.86/74.92/75.36%. Row-crop coverage was 67.41%. Dealer-family forecasting failed with 47% zero months and best validation WAPE .777. Territorial forecasts can reflect censored sales. Use for provisional planning only.

**Customer and CRM review.** The two forests use 150 trees, leaf minimum 100 and feature fraction .3. Platt operates on clipped probability logits. The package stores coefficients with each fitted estimator. Current-vs-prior raw scores agree to 2.23e−16. Brier scores are for inspected outcomes before current withholding.

| Task | Choice and competing evidence | Validation / inspected AP | Inspected ROC / Brier | Restriction |
|---|---|---|---|---|
| CRM wins | Forest with Platt, ahead of stage rate and logistic (.470 validation AP) | .489 / .420 | .805 / .1001 | Rank wins. Loss risk is the complement |
| Parts | Histogram boosting, 7 leaves, minimum 20, 250 iterations at .05, raw probabilities. Beats spend and logistic (.781) | .791 / .802 | .795 / .1847 | Parts only. Service propensity unsupported |
| Replacement | Forest with Platt. Age/hours plus quote rule depends heavily on CRM | .400 / .421 | .843 / .0656 | Review only, excluded from growth |
| Win-back | XGBoost depth 2, child weight 20, 250 trees at .05 with Platt. Silence × value failed as predictor | .568 / .527 | .783 / .1554 | Exploratory likelihood where permitted |
| Precision technology | Logistic inspected AP .0084, low precision at 100. Predictive alternatives rejected | Rule .005 / .005 | No served probability | Eligibility only. Rank compatibility by popularity and prior upgrades. Abstain on unknown |

Annual observed vs predicted rates for 2025 and 2026 were .133/.138 and .140/.160 for CRM, .539/.512 and .503/.512 for parts, .093/.082 and .089/.092 for replacement, .274/.269 and .241/.270 for win-back. Use package evidence/checks.json for denominators and yearly errors.

Replacement AP uses customer-family rows. Precision@100 keeps one highest score per customer per origin before cutting the list. Service limits count family rows, so deduplicate before customer budgeting. Population order below is all, no same-family open quote, no open opportunity.

| Filter | Validation n / AP / precision / lift | Inspected n / AP / precision / lift |
|---|---|---|
| all | 101798 / .400 / .800 / 9.24 | 70401 / .421 / .840 / 9.22 |
| no_family | 83049 / .096 / .203 / 5.61 | 57392 / .106 / .245 / 6.49 |
| no_open | 50873 / .081 / .210 / 7.31 | 35269 / .084 / .145 / 4.92 |

A high overall score is poor evidence for new prospecting. The qualified list has 2,525 unique parts customers only, restricted to ok/drift with probability at least .7662875711 (rounded). Typical value is 12-month parts spend divided by four. Expected gross potential is probability times typical value. No incremental sales or contact effect is estimated.

## From predictions to review

- `services/predictions.py` and `services/commercial.py` expose risk, priority, revenue, demand, comparisons and CRM metrics. Projected shortfall = max(target − forecast, 0) USD. Expected positive shortfall over validation residuals is provisional for ordering only. Priority-2.0 groups by gate then sorts by expected shortfall. Display urgency and pipeline coverage separately. Weighted priority-1.0 capture@3 .788 trailed .809 on validation. Never sum overlapping windows.
- `models/explain.py` aggregates linear log-odds contributions over the training background (maximum additive error 8.44e−15). Boosted forecasts use tree contributions on the raw ratio or log-unit scale. Opportunity SHAP groups encoded features, returning five leaders, remainder and baseline on the pre-calibration scale. No causal claim. Stored PTx rule inputs cover top records only.
- `models/applicability.py` and [ADR 0005](../architecture/adr/0005-dealer-ranking-and-applicability.md) use training 0.5–99.5 percentile envelopes, validation 99th percentile extremity and assumed .5 floor. Preserve status and reason. Withheld risk has no likelihood. Revenue can fall back to trailing sales and demand to seasonal naive. Never explain a fallback as a model result.
- `services/opportunities.py` separates likelihood and historical review. Win-back requires at least 12 quiet months and 1.5 times the usual gap. Of 1,843 eligible, 444 abstain. historical_review filters before limiting, orders by descending 36-month spend then customer ID, and excludes probabilities and contributions. Independent flagged AP exceeded the remaining cohort on draw A and fell below on B/C. Keep withholding unchanged.
- S7 remains monitor-only. The same-month revenue rule missed most events. The deployed peer-share anomaly prompt uses absolute z above 3.5. Separate confirmation operating points 3.868944 and 3.396232 each caught 7/9 events. Alerts exceeded budgets by two and one respectively, with 25 and 54 false alerts. Do not retune.
- Exact assignment produced 140 distinct voluntary transfers. Check owner, aged surplus, brand, receiver slots, transport and positive modeled benefit. Minimum $2,080.92 under assumed 120/450 miles and 8% annual carry. Both dealers must consent and a human must approve. Allocation compares stock plus planned units with territory demand split by trailing share. 697 pairs reviewed, four stocked pairs lacked share. These are planning assumptions.
- Price ±15% and financing ±3 percentage points inclusive. Assumed elasticities −1.2 and −.05. The service rejects invalid types, NaN, infinities and out-of-range inputs with ValueError before scenario arithmetic. Retain assumption provenance on valid estimates. The independent gate must retest this correction.
- Dealer comparison, CRM stages, inventory and geography describe synthetic history. County market share, external competitive or market conclusions, next-best action, decisions and outcome learning require separate evidence or systems.

## Mart and serving integrity

`pipelines/gold/marts.py` produces a separate DuckDB. Row counts for the exact candidate follow.

| Mart | Rows |
|---|---:|
| mart_crm_pipeline | 156,567 |
| mart_customer_features | 15,000 |
| mart_dealer_month | 6,960 |
| mart_demand_history | 2,023 |
| mart_equipment_lifecycle | 67,778 |
| mart_financing | 6,675 |
| mart_growth_opportunities | 2,525 |
| mart_inventory_health | 160,915 |
| mart_predictions_dealer_risk | 5,280 |
| mart_predictions_demand | 4,935 |

Independent SQL checked business invariants across all ten. The separate rehearsal compares fields against a rebuild. The new reuse path checks warehouse build and date, trusted file hashes, manifest identity, model and policy versions, exact ordered schema fingerprint, table inventory and counts. Missing, unexpected or mismatched files fail closed. The package manifest and DuckDB hashes come from the independent inventory. Unsealed scratch output has only a process-local trust record. After restart use a fresh isolated root for such builds.

`services/integrity.py` checks the code-owned config/candidate_integrity.json pin against the warehouse, model files and policy before loading. The outer anchor is artifacts/evaluation/ml/v2/remediation_digest.json. The policy checksum is 7c3894bf43385def8be84e688a2d2966e70c826598ece9ae71ea0e988df52623. QueryCache verifies before lookup and versions by root, metric, dataset, model IDs, applicability ID, policy digest and index. Defaults are 512 entries, 64 MiB serialized estimate, one hour and 512 timings per hit/miss history. A failed version check blocks return. Rotation between two trusted releases has not been demonstrated.

Use [the session commands](../sessions/2026-12-16_data_ml_consolidation.md) to check without refitting. For remaining application and operational scope see [traceability](../architecture/TRACEABILITY.md). No independent approval, deployment, RAG, MCP or approval workflow is implied.
