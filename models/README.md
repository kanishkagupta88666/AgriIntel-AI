# models: dealer risk and revenue forecasts

**Purpose.** Predict which dealers will miss their retail target over the next 3 complete months, forecast their revenue, and explain the ranking. All data is synthetic; scores show the pipeline works, not external validity.

| File | Responsibility |
|---|---|
| `data.py` | Loads the needed tables from the active Gold snapshot (read-only) |
| `features.py` | Point-in-time dealer-month features (`build_features`), forward labels (`build_labels`, all `label_*`), panel with chronological split |
| `evaluation.py` | PR-AUC, ROC-AUC, Brier, precision, recall, precision@K, calibration table, WAPE, MAE, bias, Platt, dealer-cluster bootstrap |
| `risk.py` | Majority, prevalence and two rule baselines; logistic regression; XGBoost; selection on validation only |
| `revenue.py` | Seasonal naive, trailing baselines, XGBoost median regression of revenue / size base (loss = absolute USD error) |
| `explain.py` | SHAP (XGBoost, interventional, 200 background rows) and exact linear attributions; additivity check |
| `train.py` | `python -m models.train`: train, evaluate once on test, publish immutable folders and set IDs in `gold/active.json` |

**Outputs** under `$AGRIINTEL_DATA_ROOT/models/<model_id>/`: `model.joblib`, `card.json` (metrics, features, limitations), `predictions.parquet` (every origin), `contributions.parquet`, `feature_values.parquet`; forecast folders hold `residuals.json`. Model IDs include the pipeline version; a published ID is never overwritten. Served by `services/predictions.py`.

**Point in time.** Origin = month end; first origin 2023-03-31 (15 months of history). Splits by outcome window (`validation.leakage.assign_split`): train windows inside 2022 to 2024, validation 2025, test 2026-01 to 2026-10; crossing windows purged; origin 2026-10-31 is inference. No synthetic macro or public observation is used (audit G-10; 96% of public rows lack release dates). Truncation invariance is tested on fixtures and on generated data.

**Verify:** `.venv/bin/python -m pytest tests/ml tests/services -q`.
