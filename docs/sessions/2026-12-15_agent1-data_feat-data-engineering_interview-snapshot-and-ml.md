# Session 2: interview snapshot, risk model, revenue forecast (Agent 1)

- **Date:** 2026-12-15. **Agent / branch:** agent1-data / `feat/data-engineering`. **Commits:** `79c860c`, `ebbff82`, `2a8ceb8`, `3a5498d`.
- **Objective:** publish the interview snapshot, then train and evaluate dealer risk and revenue models with point-in-time features. All data is SYNTHETIC.

## Implementation
- **Snapshot:** `syn-interview-s42-v1a.2-00e438b8bd`, 1,717,914 rows, 19 tables, 13.75 MB Parquet / 29.6 MB DuckDB. Build 4.2 s, peak 798 MB. Validator 189 pass / 0 fail / 2 skip (seeds 7 and 2026 too). `build_info` dates are DATE. Dev snapshot untouched.
- **`models/`:** features, evaluation, risk, revenue, explain, train (see `models/README.md`). **`services/predictions.py`:** `predict_dealer_risk`, `rank_risks`, `explain_prediction`.
- **Published models** (immutable, in `$AGRIINTEL_DATA_ROOT/models/`): `risk-logistic-00e438b8bd-4a2e6753`, `forecast-xgboost-00e438b8bd-8adcfd4e`. The earlier pair (`...b2402809`, `...89ad7e2a`, pipeline 1.0) has a report-key collision in by_year/by_segment and is superseded; it stays on disk.
- Training and publishing: 20.7 s, 640 MB peak.

## Results (test = 960 rows, 8 origins, 2026-01..2026-10; prevalence 45.2%)
| Model | PR-AUC | ROC-AUC | P@10 |
|---|---|---|---|
| Miss-rate baseline | 0.452 | 0.500 | 0.700 |
| Seasonal-naive rule | 0.481 | 0.536 | 0.475 |
| Trailing-attainment rule | 0.569 | 0.639 | 0.613 |
| **Logistic (chosen)** | **0.816** (0.759 to 0.863) | 0.843 | 0.925 |
| XGBoost | 0.805 | 0.826 | 0.938 |

- Train 2,280 rows (73.9% positive), validation 1,200 (62.4%). XGBoost minus logistic on validation PR-AUC: +0.003 (CI −0.006 to +0.014), so the simpler model is kept. Test CI for the difference: −0.011 (−0.040 to +0.015).
- Logistic by test territory: PR-AUC 0.69 (T03, 23% prevalence) to 0.93 (T05). By year: 2025 test 0.849, 2026 test 0.809.
- Calibration (test, logistic, deciles): mostly close, but over-predicts in the middle (predicted 0.70, observed 0.49 in decile 7) and in decile 5 (0.46 vs 0.35).
- **Revenue (WAPE):** XGBoost 0.190 (0.176 to 0.205), MAE $874,680, bias −0.080; seasonal naive 0.328; trailing 12-month/4 0.299; trailing 3-month 0.366. Validation gain over seasonal naive 0.167 (0.142 to 0.197). 80% interval test coverage 0.774. Worst segment: small dealers (0.242).
- **SHAP additivity:** max error 1e-14 (logistic), 1.7e-6 (XGBoost), tolerance 1e-4.

## Insights
- **Verified observation (synthetic):** prevalence falls 74% → 62% → 45% across train, validation and test. This follows the scripted macro path and backward-looking targets (audit 5.1), not a real market effect. Report per year; do not tune the simulator to it.
- **Verified (validation only, logistic):** removing the pipeline and conversion features cuts validation PR-AUC from 0.892 to 0.766 and ROC-AUC from 0.845 to 0.637. Pipeline features alone give 0.744. **Hypothesis, not checked:** the generator back-dates each sale's opportunity record, so open pipeline may encode the outcome. Until the generator is reviewed, treat the headline risk score as an upper bound.
- **Limitation:** the scores demonstrate a working leak-free pipeline on simulated data, not forecasting skill in a real market.

## Decisions and deviations
- The shipped risk model is the train-fitted model plus its validation-fitted Platt calibrator, not a train+validation refit. Methodology doc should note this.
- No macro or public features (G-10 unresolved; public rows lack release dates).
- Models for utilization, service, replacement, PTx, win-back and financing were NOT trained: labels and behavior are not validated.

## Tests and commands
`pytest tests -rxs`: 202 passed, 4 skipped (public-data downloads absent). Commands: `python -m pipelines.synthetic.generate`, `python -m pipelines.gold.publish`, `python -m models.train`.

## Issues for the lead
1. `validation.leakage.check_split_assignment` false-fails on a correct frame under pandas 3.1.1 (empty `.assign(Series)` adopts the Series index). Not edited.
2. G-10: `synthetic_macro_scenario` needs `TRUNCATION_SPEC` coverage.
3. `active.json` points at the interview build and the models above; dev snapshot `build_info` still has text dates.

## Not done / next
Pipeline-ablation follow-up with the generator owner (back-dated opportunities); realism gaps G-01, G-03..G-07, G-09, G-14, G-17 with generator 1a.3 and 3-seed revalidation; `services/cache.py`; Q-01 profiling charts; update `docs/ml/ML_METHODOLOGY.md` (refit deviation); traceability rows; insights register entries.
