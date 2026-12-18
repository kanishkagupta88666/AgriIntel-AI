# P0.3 session: schema v2 predictive core checkpoint

- **Session ID / date:** 7b4d2863-063d-4f0f-a035-0750b1599f6b, 2026-12-16. **Agent / branch:** Agent 1 (data and ML), `feat/data-engineering`.
- **Objective:** restore the end-to-end commercial decision scenario on the approved generator 2.0 candidates (first checkpoint of P0.3).

## Changes
Merged `6c8e7ed`. New: `config/models.json`, `models/{candidates,candidate_run,demand,evaluate_candidates}.py`, `pipelines/features/`, `services/{commercial,cache}.py`, tests, `docs/ml/FEATURES.md`. Changed: dealer features (+12 v2 columns), loader (all tables), model folders (checksums, training config, global SHAP), `services/metrics.py` (null `published_at`), `pipelines/gold/package_candidate.py` (checksum the package manifest in future packages). Folder responsibilities: see each component README.

## Design decisions
Candidates are named explicitly and verified; models go to a private preview root, never the shared `gold/` or `models/`. Demand uses XGBoost. Priority rule `priority-1.0` is documented in `services/commercial.py`; expected shortfall is not multiplied by probability.

## Data and partitions
No dataset change; approved data not regenerated. Splits: train 2022 to 2024, validation 2025, test 2026, crossing windows purged. Dealer rows 2280/1200/960; demand rows 16146/8424/7020 label rows are reported per split in `demand_report.json`. Predictions are Parquet inside each model folder; no new Gold tables are persisted.

## Commands and results
`python -m models.candidate_run`; `python -m models.evaluate_candidates`; `pytest tests -q -rxs`: 301 passed, 4 skipped (public files not downloaded in this checkout); `uv pip check`: compatible; strict-v2 validator on the three packages: 312 pass, 0 fail, 2 skip each; package checksums 0 failures. Measured model results and insights: [ML methodology](../ml/ML_METHODOLOGY.md) section 11, insights T-40 to T-43, `artifacts/evaluation/ml/v2/`.

## For the integration lead
- `PACKAGE_MANIFEST.json` in the three approved packages is not covered by their `SHA256SUMS`; the loader cross-checks it against the checksummed Bronze manifest instead.
- `docs/architecture/INTERFACE_CONTRACTS.md` should list `rank_priorities`, `forecast_demand`, `compare_dealers`, `get_crm_stage_metrics` and the `demand_model_id` key of `active.json`.

## Limitations and blockers
Synthetic data only. Models are not published or activated. SHAP exists for risk only (not revenue or demand). The ranking weights show no measured gain. No action outcomes exist.

## Next
Replacement propensity, parts and service, PTx cross-sell, inactivity and win-back, CRM conversion risk, anomaly detection (S7 investigation), trade optimisation, allocation review, pricing and financing scenarios, growth opportunities, geographic intelligence, `find_trade_candidates`, `simulate_scenario`, persisted Gold marts, SHAP for forecasts. README sections updated: status table and performance row.

## Second checkpoint: opportunity, operations and market services
Added `pipelines/features/customer.py`, `models/{opportunities,operations,opportunity_run,evaluate_opportunities,evaluate_anomalies}.py`, `services/opportunities.py`, cache warming, tests. Results: [ML methodology](../ml/ML_METHODOLOGY.md) section 12; insights T-44 to T-47. Commands: `python -m models.opportunity_run`, `python -m models.evaluate_opportunities`, `python -m models.evaluate_anomalies --scenarios <dir>` (the S7 scenario builds are generated into scratch and are not kept).

**Defect found and fixed in my own code:** the first ranker run used units whose product was not yet launched at the origin (truncation invariance failed on three builders). The feature filter was fixed, the leaked preview bundle deleted and rebuilt; no number from it is quoted.

**For the integration lead:** data defect T-44 (generator, not changed here); the interface contract should add the `services/opportunities.py` functions and `opportunity_bundle_id`; the G-10 rule `product -> launched_on` drops owned legacy units from any builder that joins the product table.

**Limitations now:** the "Next" list above is done except competitor and public market intelligence (not in the approved data), persisted warehouse Gold marts (scored marts are Parquet in the model folders), per-prediction SHAP beyond dealer risk, ranker ablations.
