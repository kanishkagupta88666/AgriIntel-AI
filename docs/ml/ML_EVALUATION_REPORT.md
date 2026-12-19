# ML evaluation report

> **Historical record.** Statements that approval is pending predate the [independent decision](ML_READINESS_INDEPENDENT.md), which approved integration with limits. Current state: [final handover](../handover/FINAL_PROJECT_HANDOVER.md).

> **Historical study only.** [Frozen serving results and limits](ML_REMEDIATION.md) supersede the recommendations below. Risk uses C=1 and threshold 0.4779. Demand uses Poisson. Replacement is review-only. Parts exclude service propensity. Withheld win-back uses historical spend only. Independent approval pending.

> **Synthetic data only.** Nothing here is AGCO or real-market performance. The 2026 test windows and seeds 7 and 2026 had been inspected before this study, so their results are not fresh unseen evidence. **ML Readiness Gate: NOT APPROVED** (independent review pending).

Interactive version (all plots, trials and thresholds): `$AGRIINTEL_DATA_ROOT/reports/ml_evaluation_v2.html`, built by `python -m models.study.report`.

## Business framing

| Task | Business problem and decision | Target / horizon / unit | User and output | Costly error | Accept when | Abstain or fall back when |
|---|---|---|---|---|---|---|
| Dealer target-miss risk | Which dealers will miss retail target; where to spend a manager's week | miss of 3-month retail target; dealer x month end | sales director: calibrated probability, ranked list | missed risk on a large dealer | beats rule baselines on validation; calibrated | no usable target: insufficient_evidence |
| Retail revenue forecast | How large is the gap to target | dealer retail revenue, next 3 months; dealer x month end | director: point, 80% interval, shortfall | under-forecasting a shortfall | beats seasonal naive and historical mean WAPE | model build mismatch: fail closed |
| Territory x family demand | What supply each territory needs | units in month +1..+3 | planner: units with interval | stock-out or excess allocation | beats best baseline WAPE on validation | dealer x family level: too sparse, share out territory forecast only |
| CRM conversion | Which open opportunities are at risk | won within 3 months; open opportunity x quarter end | sales manager: probability | ignoring a winnable deal | beats stage-rate rule | no open opportunity |
| Parts purchase | Who to contact for aftermarket | parts line within 3 months; owning customer | parts manager: ranked list | wasted outreach | beats trailing-spend rule | no owned unit |
| Equipment replacement | Who may buy the same family again | purchase within 6 months; customer x owned family | sales: ranked prospects | wasted visit on expensive equipment | beats age-and-hours rule at review capacity | product not yet launched: no family |
| PTx cross-sell | Which compatible upgrade to offer | upgrade bought for the unit within 3 months | specialist: eligible opportunities | recommending an incompatible product | eligibility exact; a propensity only if precision is useful | compatibility unknown or incompatible |
| Win-back | Which inactive customers to review | any transaction within 6 months; eligible inactive customer | account manager: review list | chasing lost customers | ranking returns more than random eligible | not eligible; quiet longer than training saw: listed without a likelihood |
| Anomaly detection | Early warning of unusual demand | dealer-month lead count | analyst: alerts | alert fatigue | recall and precision within an alert budget on unseen cases | fewer than 12 months of history |
| Dealer priority ranking | Which three dealers first | realized 3-month shortfall | director: top 3 | missing the largest exposure | expected shortfall orders; urgency and actionability are review criteria | probability withheld: manual review; no target: insufficient evidence |
| Voluntary trade optimisation | Move aged stock where it can sell | one-off assignment at the snapshot | dealer principals: proposals | infeasible or unwanted move | zero constraint violations; not below greedy | no receiver shortfall or brand right; always needs consent |
| Allocation review | Over or under supply next quarter | dealer x family, 3 months | planner: flags | acting on a noisy gap | reconciles with stock and plan | missing forecast |
| Price and financing scenario | What-if on price and rate | 3-month units and margin | commercial lead: ranges | reading a scenario as a forecast | directionally consistent and bounded | outside the supported range |

## risk

Champion **logistic**, challenger xgboost. Test values are previously inspected.

| model | val AP | test AP | ROC | Brier | ECE | P@10 | lift | fit s |
|---|---|---|---|---|---|---|---|---|
| dummy: training prevalence | 0.588 | 0.445 | 0.500 | 0.3041 | 0.239 | 0.725 | 1.63 |  |
| rule: seasonal-naive attainment | 0.593 | 0.421 | 0.477 | 0.2675 | 0.141 | 0.338 | 0.74 |  |
| rule: trailing attainment | 0.639 | 0.562 | 0.621 | 0.2521 | 0.123 | 0.662 | 1.50 |  |
| logistic | 0.822 | 0.728 | 0.761 | 0.2004 | 0.068 | 0.900 | 2.04 | 0.03 |
| tree | 0.648 | 0.531 | 0.622 | 0.2505 | 0.121 | 0.700 | 1.58 | 0.03 |
| random_forest | 0.740 | 0.670 | 0.714 | 0.2172 | 0.068 | 0.825 | 1.87 | 0.23 |
| hist_gbm | 0.766 | 0.699 | 0.751 | 0.2051 | 0.065 | 0.812 | 1.83 | 0.68 |
| xgboost | 0.772 | 0.685 | 0.735 | 0.2080 | 0.056 | 0.863 | 1.95 | 0.17 |

Ablation (logistic, validation AP; all features 0.822):

| feature group | without it | drop |
|---|---|---|
| F0 sales and season | 0.652 | 0.170 |
| F1 dealer | 0.828 | -0.005 |
| F2 inventory and allocation | 0.826 | -0.004 |
| F3 CRM pipeline | 0.775 | 0.047 |
| F4 engagement and aftermarket | 0.824 | -0.002 |
| F5 financing and margin | 0.819 | 0.004 |

| learning curve rows | train AP | validation AP |
|---|---|---|
| 285 | 0.958 | 0.766 |
| 703 | 0.960 | 0.792 |
| 2280 | 0.930 | 0.822 |

## conversion

Champion **random_forest**, challenger hist_gbm. Test values are previously inspected.

| model | val AP | test AP | ROC | Brier | ECE | P@100 | lift | fit s |
|---|---|---|---|---|---|---|---|---|
| dummy: training prevalence | 0.134 | 0.138 | 0.500 | 0.1188 | 0.065 | 0.000 | 0.00 |  |
| rule: stage win rate | 0.247 | 0.247 | 0.640 | 0.1178 | 0.062 | 0.467 | 3.41 |  |
| logistic | 0.470 | 0.411 | 0.809 | 0.0996 | 0.019 | 0.700 | 5.11 | 0.14 |
| tree | 0.466 | 0.406 | 0.803 | 0.1000 | 0.023 | 0.713 | 5.24 | 0.41 |
| random_forest | 0.489 | 0.420 | 0.805 | 0.1001 | 0.027 | 0.807 | 5.89 | 1.95 |
| hist_gbm | 0.489 | 0.424 | 0.809 | 0.0993 | 0.025 | 0.787 | 5.77 | 1.14 |
| xgboost | 0.488 | 0.422 | 0.807 | 0.0995 | 0.025 | 0.783 | 5.72 | 0.37 |

Ablation (random_forest, validation AP; all features 0.488):

| feature group | without it | drop |
|---|---|---|
| F0 opportunity age and stage | 0.404 | 0.085 |
| F1 product and value | 0.487 | 0.001 |
| F3 CRM pipeline | 0.488 | 0.001 |
| F4 engagement | 0.410 | 0.079 |
| F5 financing | 0.415 | 0.073 |

| learning curve rows | train AP | validation AP |
|---|---|---|
| 14314 | 0.456 | 0.477 |
| 30647 | 0.467 | 0.485 |
| 95487 | 0.482 | 0.489 |

## aftermarket

Champion **hist_gbm**, challenger xgboost. Test values are previously inspected.

| model | val AP | test AP | ROC | Brier | ECE | P@200 | lift | fit s |
|---|---|---|---|---|---|---|---|---|
| dummy: training prevalence | 0.516 | 0.515 | 0.500 | 0.2498 | 0.016 | 0.545 | 1.06 |  |
| rule: trailing parts spend | 0.711 | 0.729 | 0.735 | 0.2161 | 0.072 | 0.902 | 1.75 |  |
| logistic | 0.781 | 0.789 | 0.779 | 0.1914 | 0.006 | 0.965 | 1.88 | 0.16 |
| tree | 0.783 | 0.794 | 0.790 | 0.1860 | 0.005 | 0.963 | 1.87 | 0.41 |
| random_forest | 0.789 | 0.800 | 0.794 | 0.1852 | 0.008 | 0.968 | 1.88 | 2.85 |
| hist_gbm | 0.791 | 0.802 | 0.795 | 0.1847 | 0.009 | 0.978 | 1.90 | 1.53 |
| xgboost | 0.791 | 0.803 | 0.795 | 0.1844 | 0.007 | 0.977 | 1.90 | 0.64 |

Ablation (hist_gbm, validation AP; all features 0.790):

| feature group | without it | drop |
|---|---|---|
| F0 purchase history | 0.789 | 0.001 |
| F1 customer profile | 0.763 | 0.028 |
| F3 CRM pipeline | 0.791 | -0.000 |
| F4 engagement and aftermarket | 0.767 | 0.023 |

| learning curve rows | train AP | validation AP |
|---|---|---|
| 9639 | 0.806 | 0.781 |
| 28766 | 0.782 | 0.788 |
| 95262 | 0.775 | 0.791 |

## replacement

Champion **random_forest**, challenger hist_gbm. Test values are previously inspected.

| model | val AP | test AP | ROC | Brier | ECE | P@100 | lift | fit s |
|---|---|---|---|---|---|---|---|---|
| dummy: training prevalence | 0.087 | 0.091 | 0.500 | 0.0828 | 0.005 | 0.080 | 0.88 |  |
| rule: age and hours | 0.327 | 0.349 | 0.750 | 0.0715 | 0.014 | 0.870 | 9.56 |  |
| logistic | 0.395 | 0.421 | 0.841 | 0.0658 | 0.006 | 0.875 | 9.61 | 0.52 |
| tree | 0.379 | 0.401 | 0.834 | 0.0662 | 0.006 | 0.815 | 8.96 | 1.39 |
| random_forest | 0.400 | 0.421 | 0.843 | 0.0656 | 0.004 | 0.860 | 9.45 | 5.38 |
| hist_gbm | 0.402 | 0.425 | 0.846 | 0.0654 | 0.007 | 0.860 | 9.45 | 3.61 |
| xgboost | 0.402 | 0.424 | 0.845 | 0.0655 | 0.009 | 0.880 | 9.67 | 1.35 |

Ablation (random_forest, validation AP; all features 0.400):

| feature group | without it | drop |
|---|---|---|
| F0 purchase history | 0.399 | 0.000 |
| F1 customer profile | 0.400 | -0.000 |
| F3 CRM pipeline | 0.313 | 0.087 |
| F4 engagement and aftermarket | 0.394 | 0.005 |
| F2 equipment fleet | 0.382 | 0.018 |

| learning curve rows | train AP | validation AP |
|---|---|---|
| 22889 | 0.455 | 0.395 |
| 67468 | 0.446 | 0.401 |
| 222423 | 0.426 | 0.400 |

## ptx

Champion **logistic**, challenger xgboost. Test values are previously inspected.

| model | val AP | test AP | ROC | Brier | ECE | P@100 | lift | fit s |
|---|---|---|---|---|---|---|---|---|
| dummy: training prevalence | 0.003 | 0.003 | 0.500 | 0.0057 | 0.049 | 0.000 | 0.00 |  |
| rule: popularity x prior upgrades | 0.005 | 0.005 | 0.602 | 0.0033 | 0.000 | 0.013 | 4.18 |  |
| rule: acreage (compatibility + farm size) | 0.005 | 0.005 | 0.596 | 0.0033 | 0.000 | 0.003 | 0.96 |  |
| rule: compatibility only (random order) | 0.003 | 0.003 | 0.500 | 0.0033 | 0.000 | 0.000 | 0.00 |  |
| logistic | 0.008 | 0.008 | 0.721 | 0.0033 | 0.000 | 0.017 | 5.16 | 0.12 |
| tree | 0.007 | 0.007 | 0.705 | 0.0033 | 0.000 | 0.023 | 7.20 | 0.29 |
| random_forest | 0.008 | 0.009 | 0.718 | 0.0033 | 0.000 | 0.020 | 6.53 | 2.92 |
| hist_gbm | 0.008 | 0.009 | 0.727 | 0.0033 | 0.000 | 0.020 | 5.79 | 1.13 |
| xgboost | 0.009 | 0.009 | 0.728 | 0.0033 | 0.000 | 0.020 | 6.09 | 0.37 |

Ablation (logistic, validation AP; all features 0.008):

| feature group | without it | drop |
|---|---|---|
| F0 purchase history | 0.008 | -0.000 |
| F1 customer profile | 0.007 | 0.001 |
| F3 CRM pipeline | 0.008 | 0.000 |
| F4 engagement and aftermarket | 0.008 | 0.000 |
| F2 equipment fleet | 0.005 | 0.003 |

| learning curve rows | train AP | validation AP |
|---|---|---|
| 5091 | 0.160 | 0.008 |
| 14946 | 0.136 | 0.008 |
| 48548 | 0.134 | 0.008 |

## winback

Champion **xgboost**, challenger random_forest. Test values are previously inspected.

| model | val AP | test AP | ROC | Brier | ECE | P@100 | lift | fit s |
|---|---|---|---|---|---|---|---|---|
| dummy: training prevalence | 0.316 | 0.257 | 0.500 | 0.2100 | 0.138 | 0.250 | 0.97 |  |
| random | 0.311 | 0.268 | 0.522 | 0.1947 | 0.059 | 0.245 | 0.95 |  |
| rule: spec score (silence x value) | 0.305 | 0.280 | 0.571 | 0.1924 | 0.060 | 0.250 | 0.97 |  |
| rule: RFM | 0.373 | 0.332 | 0.639 | 0.1867 | 0.060 | 0.340 | 1.32 |  |
| rule: cycle-adjusted (least overdue first) | 0.397 | 0.363 | 0.672 | 0.1858 | 0.073 | 0.405 | 1.57 |  |
| rule: historical frequency | 0.311 | 0.253 | 0.517 | 0.1942 | 0.057 | 0.200 | 0.77 |  |
| logistic | 0.528 | 0.506 | 0.762 | 0.1598 | 0.007 | 0.640 | 2.49 | 0.01 |
| tree | 0.513 | 0.489 | 0.760 | 0.1589 | 0.026 | 0.615 | 2.40 | 0.02 |
| random_forest | 0.553 | 0.535 | 0.780 | 0.1561 | 0.030 | 0.680 | 2.65 | 0.23 |
| hist_gbm | 0.549 | 0.512 | 0.762 | 0.1608 | 0.031 | 0.650 | 2.53 | 0.33 |
| xgboost | 0.568 | 0.527 | 0.783 | 0.1554 | 0.027 | 0.655 | 2.55 | 0.07 |

Ablation (xgboost, validation AP; all features 0.568):

| feature group | without it | drop |
|---|---|---|
| F0 inactivity and value | 0.567 | 0.000 |
| F0 purchase history | 0.568 | -0.000 |
| F1 customer profile | 0.541 | 0.026 |
| F3 CRM pipeline | 0.566 | 0.002 |
| F4 engagement and aftermarket | 0.552 | 0.015 |

| learning curve rows | train AP | validation AP |
|---|---|---|
| 306 | 0.624 | 0.385 |
| 955 | 0.769 | 0.515 |
| 3317 | 0.687 | 0.568 |

## revenue forecasting

| model | val WAPE | test WAPE | MAE | RMSE | MASE | bias | coverage |
|---|---|---|---|---|---|---|---|
| seasonal_naive | 0.328 | 0.332 | 1538307.5 | 2088800.3 | 0.93 | -0.076 | 0.787 |
| last_3_months | 0.325 | 0.335 | 1554579.9 | 2071764.6 | 0.94 | 0.000 | 0.778 |
| trailing_12m_quarter | 0.264 | 0.276 | 1280949.3 | 1737838.6 | 0.78 | -0.075 | 0.779 |
| historical_mean | 0.260 | 0.262 | 1213562.5 | 1623017.7 | 0.73 | -0.033 | 0.755 |
| exp_smoothing a=0.1 b=0.0 g=0.3 | 0.358 | 0.302 | 1402284.7 | 1943249.6 | 0.82 | 0.069 | 0.848 |
| random_forest leaf=10 | 0.215 | 0.221 | 1027233.8 | 1385600.1 | 0.63 | -0.057 | 0.789 |
| xgboost depth=3 | 0.213 | 0.222 | 1028104.4 | 1384804.9 | 0.63 | -0.057 | 0.784 |
| hist_gbm leaves=7 | 0.216 | 0.222 | 1028215.7 | 1388527.1 | 0.63 | -0.065 | 0.793 |

## demand forecasting

| model | val WAPE | test WAPE | MAE | RMSE | MASE | bias | coverage |
|---|---|---|---|---|---|---|---|
| seasonal_naive | 0.222 | 0.222 | 4.6 | 6.6 | 0.68 | -0.035 | 0.765 |
| trailing_12m | 0.218 | 0.237 | 4.9 | 7.5 | 0.67 | -0.054 | 0.730 |
| historical_mean | 0.266 | 0.239 | 4.9 | 7.2 | 0.67 | 0.064 | 0.772 |
| last_value | 0.282 | 0.286 | 5.9 | 9.2 | 0.80 | 0.002 | 0.779 |
| exp_smoothing a=0.1 b=0.1 g=0.3 | 0.360 | 0.258 | 5.3 | 8.2 | 0.71 | 0.071 | 0.888 |
| croston a=0.05 | 0.230 | 0.237 | 4.9 | 7.5 | 0.66 | -0.052 | 0.753 |
| sba a=0.05 | 0.228 | 0.238 | 4.9 | 7.7 | 0.67 | -0.076 | 0.749 |
| poisson_glm alpha=0.1 | 0.202 | 0.189 | 3.9 | 5.3 | 0.65 | -0.005 | 0.769 |
| tweedie_glm alpha=0.1 | 0.203 | 0.208 | 4.3 | 6.1 | 0.64 | -0.025 | 0.739 |
| random_forest leaf=5 | 0.165 | 0.173 | 3.6 | 5.1 | 0.54 | -0.062 | 0.764 |
| xgboost reg:tweedie depth=3 | 0.162 | 0.175 | 3.6 | 5.2 | 0.54 | -0.072 | 0.778 |
| hist_gbm leaves=7 | 0.163 | 0.176 | 3.6 | 5.3 | 0.54 | -0.061 | 0.763 |

## Applicability: coverage against performance

Policy and reasons: [ADR 0005](../architecture/adr/0005-dealer-ranking-and-applicability.md). Thresholds come from validation; test rows are previously inspected and shown for description only.

| model | split | rows | warned | withheld or fallback | covered | ok or drift | flagged | fallback on flagged |
|---|---|---|---|---|---|---|---|---|
| risk | validation | 1,200 | 12 | 1 | 99.9% | AP 0.828, pred 0.587 / obs 0.586 (n=1,187) | AP 0.933, pred 0.615 / obs 0.769 (n=13) | n/a |
| risk | test | 960 | 34 | 0 | 100.0% | AP 0.739, pred 0.507 / obs 0.449 (n=926) | AP 0.624, pred 0.464 / obs 0.324 (n=34) | n/a |
| risk | inference | 120 | 13 | 0 | 100.0% | n/a | n/a | n/a |
| revenue | validation | 1,200 | 5 | 1 | 99.9% | WAPE 0.215 (n=1,194) | WAPE 0.147 (n=6) | WAPE 0.228 (n=6) |
| revenue | test | 960 | 9 | 0 | 100.0% | WAPE 0.222 (n=951) | WAPE 0.280 (n=9) | WAPE 0.390 (n=9) |
| revenue | inference | 120 | 4 | 0 | 100.0% | n/a | n/a | n/a |
| demand | validation | 1,155 | 0 | 0 | 100.0% | WAPE 0.158 (n=1,155) | n/a | n/a |
| demand | test | 945 | 0 | 0 | 100.0% | WAPE 0.170 (n=945) | n/a | n/a |
| demand | inference | 105 | 0 | 0 | 100.0% | n/a | n/a | n/a |
| replacement | validation | 101,798 | 1,018 | 0 | 100.0% | AP 0.377, pred 0.084 / obs 0.084 (n=100,780) | AP 0.783, pred 0.327 / obs 0.323 (n=1,018) | n/a |
| replacement | test | 70,401 | 2,466 | 0 | 100.0% | AP 0.387, pred 0.084 / obs 0.088 (n=67,935) | AP 0.758, pred 0.164 / obs 0.173 (n=2,466) | n/a |
| replacement | inference | 36,115 | 3,366 | 0 | 100.0% | n/a | n/a | n/a |
| aftermarket | validation | 49,240 | 474 | 0 | 100.0% | AP 0.785, pred 0.511 / obs 0.514 (n=48,766) | AP 0.977, pred 0.716 / obs 0.705 (n=474) | n/a |
| aftermarket | test | 37,673 | 1,553 | 0 | 100.0% | AP 0.794, pred 0.517 / obs 0.521 (n=36,120) | AP 0.944, pred 0.398 / obs 0.366 (n=1,553) | n/a |
| aftermarket | inference | 12,686 | 1,252 | 0 | 100.0% | n/a | n/a | n/a |
| ptx | validation | 520,752 | 2,793 | 0 | 100.0% | n/a | n/a | n/a |
| ptx | test | 415,484 | 90,846 | 0 | 100.0% | n/a | n/a | n/a |
| ptx | inference | 143,669 | 46,445 | 0 | 100.0% | n/a | n/a | n/a |
| conversion | validation | 41,515 | 1 | 0 | 100.0% | AP 0.489, pred 0.134 / obs 0.134 (n=41,514) | AP n/a, pred 0.803 / obs 1.000 (n=1) | n/a |
| conversion | test | 32,436 | 1 | 0 | 100.0% | AP 0.420, pred 0.153 / obs 0.138 (n=32,435) | AP n/a, pred 0.620 / obs 1.000 (n=1) | n/a |
| conversion | inference | 10,068 | 1 | 0 | 100.0% | n/a | n/a | n/a |
| winback | validation | 3,962 | 0 | 40 | 99.0% | AP 0.569, pred 0.318 / obs 0.318 (n=3,922) | AP 0.191, pred 0.177 / obs 0.150 (n=40) | n/a |
| winback | test | 3,223 | 0 | 355 | 89.0% | AP 0.530, pred 0.287 / obs 0.282 (n=2,868) | AP 0.330, pred 0.131 / obs 0.054 (n=355) | n/a |
| winback | inference | 1,843 | 0 | 444 | 75.9% | n/a | n/a | n/a |

**Commercial implication.** At the current origin 444 of 1,843 eligible win-back customers (24%, 22% of their 36-month spend) are listed without a likelihood: they have been quiet longer than anything in training, because history starts in 2022 and inactivity can only grow. Review them by value, not by score. Elsewhere coverage is unchanged and flagged rows carry a warning. PTx warnings (46,445 rows) reflect upgrade popularity rising over time; no probability is served for PTx.

## Methods not run

| method | why |
|---|---|
| SARIMA | Monthly series with 36 training months (three seasonal cycles) per series: seasonal ARIMA orders would be poorly identified series by series, and it cannot pool across dealers. The classical seasonal option that was run (exponential smoothing) lost clearly to pooled boosting. Also statsmodels is not in the lock file |
| LightGBM | Statistically suitable. Same model family as the histogram gradient boosting that was run, so little new information is expected; not tested. Not in the lock file |
| Survival models | Statistically suitable for replacement and win-back timing, and not evaluated: time-to-event ordering might add value. The decision asks about a fixed window, which the quarterly panel answers while excluding immature windows (censoring). No survival library in the lock file |

**Propensity is not incremental effect.** These scores say how likely an event is, not how much outreach would change it: no outreach outcomes exist, so no lift from contacting anyone is claimed.

## Drift and out-of-range inputs (train to test)

PSI above 0.25 is the usual sign of a large shift.

| task | largest PSI feature | PSI | features with PSI > 0.25 | test rows with a value outside training range |
|---|---|---|---|---|
| risk | fin_offer_rate_90d | 7.91 | 12 | 0.142 |
| conversion | dealer_win_rate_12m | 0.65 | 1 | 0.005 |
| aftermarket | days_since_purchase | 0.41 | 1 | 0.201 |
| replacement | days_since_purchase | 0.39 | 1 | 0.227 |
| ptx | upgrade_popularity | 3.16 | 2 | 0.434 |
| winback | days_since_parts | 1.12 | 6 | 0.539 |

## Anomaly detectors (development cases)

| detector | precision | recall | F1 | lead months |
|---|---|---|---|---|
| fixed ratio to trailing mean | 0.117 | 0.538 | 0.192 | 2.0 |
| rolling z-score | 0.100 | 0.462 | 0.164 | 2.0 |
| median absolute deviation | 0.102 | 0.462 | 0.167 | 2.0 |
| seasonal residual | 0.117 | 0.538 | 0.192 | 2.0 |
| EWMA residual | 0.100 | 0.462 | 0.164 | 2.0 |
| peer-share z (current) | 0.150 | 0.692 | 0.247 | 2.0 |
| isolation forest | 0.117 | 0.538 | 0.192 | 2.0 |

At 0.5 alerts per month.

## Priority ranking (validation)

| method | capture@3 | capture@10 | capture@20 |
|---|---|---|---|
| expected shortfall | 0.809 | 0.747 | 0.747 |
| projected shortfall | 0.802 | 0.776 | 0.734 |
| probability | 0.869 | 0.745 | 0.710 |
| probability x projected shortfall | 0.811 | 0.778 | 0.748 |
| exposure x urgency | 0.788 | 0.750 | 0.736 |
| exposure x actionability | 0.809 | 0.747 | 0.747 |
| priority-1.0 (gated) | 0.788 | 0.750 | 0.736 |
| gate on probability, then expected shortfall | 0.809 | 0.747 | 0.747 |
| random | 0.164 | 0.208 | 0.278 |

## Trade optimisation

| method | objective USD (assumption-based) | moves | violations | seconds |
|---|---|---|---|---|
| no action | 0 | 0 | 0 | 0.0 |
| greedy | 4,551,010 | 137 | 0 | 0.003 |
| linear programming | 4,677,638 | 140 | 0 | 0.046 |
| mixed-integer (milp) | 4,677,638 | 140 | 0 | 0.09 |
| assignment (current) | 4,677,638 | 140 | 0 | 0.0 |

