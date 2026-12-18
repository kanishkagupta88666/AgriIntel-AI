# Cards: forecasts and analytical methods

> **Historical study only.** [Frozen serving results and limits](../ML_REMEDIATION.md) supersede the recommendations below. Risk uses C=1 and threshold 0.4779. Demand uses Poisson. Replacement is review-only. Parts exclude service propensity. Withheld win-back uses historical spend only. Independent approval pending.

> **Synthetic data only.** Nothing here is AGCO or real-market performance. The 2026 test windows and seeds 7 and 2026 had been inspected before this study, so their results are not fresh unseen evidence. **ML Readiness Gate: NOT APPROVED** (independent review pending).

## Dealer retail revenue forecast

- Disposition: Approved candidate for its intended use (point forecast)
- Method: xgboost depth=3; challenger: random_forest leaf=10
- Evidence: val WAPE 0.213 vs seasonal naive 0.328; inspected test 0.222, 80% coverage 0.784
- Note: boosting and random forest tie; all beat classical methods. Served: packaged XGBoost. Intervals are empirical, not a validated distribution

## Territory x family demand

- Disposition: Approved candidate for its intended use
- Method: xgboost reg:tweedie depth=3; challenger: hist_gbm leaves=7
- Evidence: val WAPE 0.162 vs seasonal naive 0.222; inspected test 0.175, 80% coverage 0.778
- Note: large gain over seasonal naive; intervals under-cover on test. Served: packaged XGBoost

## Dealer x family demand

- Disposition: Rejected
- Method: none; challenger: none
- Evidence: 47% zero months; best validation WAPE 0.777
- Note: too sparse to forecast usefully

## Projected shortfall

- Disposition: Rule-based or deterministic alternative
- Method: max(target - forecast, 0); challenger: none
- Evidence: inspected test MAE USD 467,485
- Note: arithmetic on the forecast

## Expected shortfall

- Disposition: Provisional
- Method: validation-residual mean; challenger: projected shortfall
- Evidence: no calibrated predictive distribution demonstrated
- Note: use for ordering only, not as money at risk

## Dealer priority ranking

- Disposition: Provisional
- Method: expected shortfall (priority-2.0); challenger: priority-1.0 weighted
- Evidence: validation capture@3 0.809 vs weighted 0.788
- Note: owner decision: order by provisional expected shortfall, show projected shortfall as the money, urgency and actionability as review criteria (ADR 0005)

## Anomaly detection

- Disposition: Monitor-only
- Method: peer-share z, |z| > 3.5; challenger: isolation forest
- Evidence: development cases only: precision 0.150, recall 0.692 at 0.5 alerts a month
- Note: no independent confirmation; low precision

## Voluntary trade optimisation

- Disposition: Provisional (proposals only)
- Method: assignment (exact); challenger: greedy
- Evidence: 0 violations; greedy 0.027 below optimum
- Note: value rests on assumed distances, carrying rate and sale likelihood; needs dealer consent

## Allocation review

- Disposition: Rule-based or deterministic alternative
- Method: supply vs forecast flags; challenger: none
- Evidence: reconciles with stock and plan
- Note: planning prompt

## Price and financing scenario

- Disposition: Rule-based or deterministic alternative
- Method: assumed-elasticity what-if; challenger: Monte Carlo over assumed ranges
- Evidence: direction and bounds checks pass
- Note: elasticities are not measured; never a forecast

## Qualified growth list

- Disposition: Provisional
- Method: probability x typical value; challenger: none
- Evidence: parts and replacement only
- Note: value is gross potential; no outreach outcomes exist

## CRM stage, dealer comparison, inventory metrics

- Disposition: Approved candidate for its intended use
- Method: SQL metrics; challenger: none
- Evidence: reconciled with independent SQL (tests/gold)
- Note: deterministic

## Geographic summary

- Disposition: Provisional
- Method: territory totals; challenger: none
- Evidence: synthetic geography
- Note: no coordinates or public demand proxies joined

## Market risk and competitive intelligence

- Disposition: Blocked by missing requirements
- Method: none; challenger: none
- Evidence: public documents are not in the approved candidates
- Note: needs the lead's verified corpus and dated market series (RAG stage)

## Next-best action

- Disposition: Blocked by missing requirements
- Method: none; challenger: none
- Evidence: playbook and decision store not built
- Note: P0.6 scope

