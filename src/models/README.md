# models: dealer risk and revenue forecasts

**Purpose.** Predict which dealers will miss their retail target over the next 3 complete months, forecast their revenue, and explain the ranking. All data is synthetic; scores show the pipeline works, not external validity.

| File | Responsibility |
|---|---|
| `data.py` | Loads all tables of the snapshot `gold/active.json` names (read-only) |
| `candidates.py` | Verifies an approved candidate package (checksums, manifest, row counts) and reads it; never touches the shared `active.json` |
| `candidate_run.py` | `PYTHONPATH=src python -m models.candidate_run`: trains on the seed-42 candidate into the private preview root `$AGRIINTEL_DATA_ROOT/model_candidates/s42-v2/` |
| `opportunities.py`, `opportunity_run.py` | Replacement, parts, PTx and conversion rankers, win-back rule; builds the immutable opportunity bundle (`PYTHONPATH=src python -m models.opportunity_run`) |
| `operations.py` | Anomaly, trade optimisation (SciPy assignment), allocation and scenario rules |
| `evaluate_opportunities.py`, `evaluate_anomalies.py` | Frozen-model seed robustness, eligibility, feasibility; S7 scenarios |
| `demand.py` | Territory x family monthly unit demand, horizons 1 to 3 |
| `evaluate_candidates.py` | Seed 7/2026 robustness, ablations, ranking backtest, leakage, latency |
| `features.py` | Point-in-time dealer-month features (`build_features`), forward labels (`build_labels`, all `label_*`), panel with chronological split |
| `evaluation.py` | PR-AUC, ROC-AUC, Brier, precision, recall, precision@K, calibration table, WAPE, MAE, bias, Platt, dealer-cluster bootstrap |
| `risk.py` | Majority, prevalence and two rule baselines; logistic regression; XGBoost; selection on validation only |
| `revenue.py` | Seasonal naive, trailing baselines, XGBoost median regression of revenue / size base (loss = absolute USD error) |
| `explain.py` | SHAP (XGBoost, interventional, 200 background rows) and exact linear attributions; additivity check |
| `train.py` | `PYTHONPATH=src python -m models.train`: train, evaluate once on test, publish immutable folders and set IDs in `gold/active.json` |

**Outputs** under `$AGRIINTEL_DATA_ROOT/models/<model_id>/`: `model.joblib`, `card.json` (metrics, features, limitations), `predictions.parquet` (every origin), `contributions.parquet`, `feature_values.parquet`; forecast folders hold `residuals.json`. Model IDs include the pipeline version; a published ID is never overwritten. Served by `services/predictions.py`.

**Point in time.** Origin = month end; first origin 2023-03-31 (15 months of history). Splits by outcome window (`validation.leakage.assign_split`): train windows inside 2022 to 2024, validation 2025, test 2026-01 to 2026-10; crossing windows purged; origin 2026-10-31 is inference. No synthetic macro or public observation is used (audit G-10; 96% of public rows lack release dates). Truncation invariance is tested on fixtures and on generated data.

**Verify:** `.venv/bin/python -m pytest tests/ml tests/services -q`.

## Schema v2 preview models (not published, not activated)
Build `syn-interview-s42-v2.0-3a0ed2a85d`; config `config/models.json`. Risk `risk-logistic-3a0ed2a85d-016b4891`, revenue `forecast-xgboost-3a0ed2a85d-b93e9b6e`, demand `demand-xgboost-3a0ed2a85d-527b99d8`. Each folder has `card.json` (features, training configuration, evaluation, limitations) and `SHA256SUMS`; risk has SHAP `contributions.parquet`. Results: [ML methodology](../../docs/ml/ML_METHODOLOGY.md) section 11. Reproduce with `PYTHONPATH=src python -m models.candidate_run` then `PYTHONPATH=src python -m models.evaluate_candidates` (a model ID is never overwritten; use a fresh preview folder to retrain).
