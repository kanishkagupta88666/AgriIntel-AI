# Model selection report

> **Historical record.** Statements that approval is pending predate the [independent decision](ML_READINESS_INDEPENDENT.md), which approved integration with limits. Current state: [final handover](../handover/FINAL_PROJECT_HANDOVER.md).

> **Historical study only.** [Frozen serving results and limits](ML_REMEDIATION.md) supersede the recommendations below. Risk uses C=1 and threshold 0.4779. Demand uses Poisson. Replacement is review-only. Parts exclude service propensity. Withheld win-back uses historical spend only. Independent approval pending.

> **Synthetic data only.** Nothing here is AGCO or real-market performance. The 2026 test windows and seeds 7 and 2026 had been inspected before this study, so their results are not fresh unseen evidence. **ML Readiness Gate: NOT APPROVED** (independent review pending).

Champion rule for classification: the simplest candidate whose validation average precision is not significantly below the best (paired cluster bootstrap), with serving exceptions recorded in config/models.json. Forecasting: lowest validation WAPE. The rule was written after earlier models' test results had been seen; it uses training and validation data only.

Dispositions are the implementer's recommendation, not approval.

| capability | disposition | champion or method | challenger | evidence | reason |
|---|---|---|---|---|---|
| Dealer target-miss risk | Approved candidate for its intended use (ranking and monitoring) | logistic | xgboost | val AP 0.822 (prevalence baseline 0.588), val P@10 0.960; inspected test AP 0.728, P@10 0.900, ECE 0.068 | clear gain over rules, calibrated, simple. Served model: the packaged logistic (C=1.0), same family |
| Dealer retail revenue forecast | Approved candidate for its intended use (point forecast) | xgboost depth=3 | random_forest leaf=10 | val WAPE 0.213 vs seasonal naive 0.328; inspected test 0.222, 80% coverage 0.784 | boosting and random forest tie; all beat classical methods. Served: packaged XGBoost. Intervals are empirical, not a validated distribution |
| Territory x family demand | Approved candidate for its intended use | xgboost reg:tweedie depth=3 | hist_gbm leaves=7 | val WAPE 0.162 vs seasonal naive 0.222; inspected test 0.175, 80% coverage 0.778 | large gain over seasonal naive; intervals under-cover on test. Served: packaged XGBoost |
| Dealer x family demand | Rejected | none | none | 47% zero months; best validation WAPE 0.777 | too sparse to forecast usefully |
| Projected shortfall | Rule-based or deterministic alternative | max(target - forecast, 0) | none | inspected test MAE USD 467,485 | arithmetic on the forecast |
| Expected shortfall | Provisional | validation-residual mean | projected shortfall | no calibrated predictive distribution demonstrated | use for ordering only, not as money at risk |
| Dealer priority ranking | Provisional | expected shortfall (priority-2.0) | priority-1.0 weighted | validation capture@3 0.809 vs weighted 0.788 | owner decision: order by provisional expected shortfall, show projected shortfall as the money, urgency and actionability as review criteria (ADR 0005) |
| CRM conversion risk | Approved candidate for its intended use (ranking) | random_forest | hist_gbm | val AP 0.489 (prevalence baseline 0.134), val P@100 0.845; inspected test AP 0.420, P@100 0.807, ECE 0.027 | far above the stage-rate rule |
| Parts and service | Approved candidate for its intended use (ranking) | hist_gbm | xgboost | val AP 0.791 (prevalence baseline 0.516), val P@200 0.961; inspected test AP 0.802, P@200 0.978, ECE 0.009 | better than trailing spend; high base rate limits lift |
| Equipment replacement | Approved candidate for its intended use (prospect ranking) | random_forest | hist_gbm | val AP 0.400 (prevalence baseline 0.087), val P@100 0.813; inspected test AP 0.421, P@100 0.860, ECE 0.004 | for customers with no open quote the age-and-hours rule has no lift and the model does; precision there is modest |
| PTx cross-sell | Rule-based or deterministic alternative (eligibility only) | rule: popularity x prior upgrades | xgboost | val AP 0.005 (prevalence baseline 0.003), val P@100 0.015; inspected test AP 0.005, P@100 0.013, ECE 0.000 | no model is useful at outreach capacity: list compatible opportunities without a probability; predictive approach rejected |
| Customer win-back | Approved candidate for its intended use (review ranking) | xgboost | random_forest | val AP 0.568 (prevalence baseline 0.316), val P@100 0.693; inspected test AP 0.527, P@100 0.655, ECE 0.027 | ranks likelihood of return, not effect of contact; the specified silence x value score is rejected |
| Anomaly detection | Monitor-only | peer-share z, \|z\| > 3.5 | isolation forest | development cases only: precision 0.150, recall 0.692 at 0.5 alerts a month | no independent confirmation; low precision |
| Voluntary trade optimisation | Provisional (proposals only) | assignment (exact) | greedy | 0 violations; greedy 0.027 below optimum | value rests on assumed distances, carrying rate and sale likelihood; needs dealer consent |
| Allocation review | Rule-based or deterministic alternative | supply vs forecast flags | none | reconciles with stock and plan | planning prompt |
| Price and financing scenario | Rule-based or deterministic alternative | assumed-elasticity what-if | Monte Carlo over assumed ranges | direction and bounds checks pass | elasticities are not measured; never a forecast |
| Qualified growth list | Provisional | probability x typical value | none | parts and replacement only | value is gross potential; no outreach outcomes exist |
| CRM stage, dealer comparison, inventory metrics | Approved candidate for its intended use | SQL metrics | none | reconciled with independent SQL (tests/gold) | deterministic |
| Geographic summary | Provisional | territory totals | none | synthetic geography | no coordinates or public demand proxies joined |
| Market risk and competitive intelligence | Blocked by missing requirements | none | none | public documents are not in the approved candidates | needs the lead's verified corpus and dated market series (RAG stage) |
| Next-best action | Blocked by missing requirements | none | none | playbook and decision store not built | P0.6 scope |

**Propensity is not incremental effect.** These scores say how likely an event is, not how much outreach would change it: no outreach outcomes exist, so no lift from contacting anyone is claimed.

Demand is forecast by territory and product family. That is the supported alternative to the rejected dealer-family model and is not a dealer-family forecast.

## Methods not run

| method | why |
|---|---|
| SARIMA | Monthly series with 36 training months (three seasonal cycles) per series: seasonal ARIMA orders would be poorly identified series by series, and it cannot pool across dealers. The classical seasonal option that was run (exponential smoothing) lost clearly to pooled boosting. Also statsmodels is not in the lock file |
| LightGBM | Statistically suitable. Same model family as the histogram gradient boosting that was run, so little new information is expected; not tested. Not in the lock file |
| Survival models | Statistically suitable for replacement and win-back timing, and not evaluated: time-to-event ordering might add value. The decision asks about a fixed window, which the quarterly panel answers while excluding immature windows (censoring). No survival library in the lock file |

## Rejected models and failed experiments

| experiment | outcome |
|---|---|
| First replacement/parts/PTx run used units of unlaunched products | found by truncation invariance; fixed; no number from it is quoted |
| Excluding such units entirely (second attempt) | distorted fleet history; replaced by keeping the unit with unknown product |
| Age-and-hours rule 'matches' the model at top 100 | true only because of open CRM quotes; rejected for prospecting |
| Win-back spec score (silence x value) | no better than random; rejected |
| Same-month revenue anomaly rule | recall 0 to 0.33 on injections; replaced by the lead-count rule |
| Urgency and actionability weighting | no capture gain on validation or test |
| PTx propensity (all families) | precision too low for outreach |

## Limitations and open items

- Test windows and seeds 7/2026 are previously inspected.
- Independent confirmation of anomaly thresholds and frozen-model stress scenarios (rates, supply, demand, launches, missing public data) is blocked: new datasets need authorisation.
- F6 public macro features blocked: no eligible observations.
- About 69% of next-quarter sales are already open pipeline: a simulator property that flatters pipeline features.
- Farm-size concentration is extreme.
- Data defect T-44: some legacy fleet records name products launched years later.
- Applicability thresholds rest on very few flagged validation rows for risk, revenue and conversion, and the 0.5 floor is an assumption.
- Inactivity features grow with the length of history (left-censored from 2022): capping them needs retraining, which was not done.
- PTx (a rule) has stored explanations for the top 500 records only; others return explanation_unavailable.
- Expected shortfall is a provisional ordering score; no predictive distribution has been validated.
- PACKAGE_MANIFEST.json of the approved data packages is not covered by their checksums.
