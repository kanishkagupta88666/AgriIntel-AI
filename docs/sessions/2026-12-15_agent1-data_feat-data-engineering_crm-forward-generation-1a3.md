# Session 3 checkpoint: circular import fix, forward CRM generation (generator 1a.3), re-evaluation

- **Date:** 2026-12-15. **Agent / branch:** agent1-data / `feat/data-engineering`, from `613e7d7`. All data SYNTHETIC.
- **Scope done:** items 1 and 2 of the assignment, the validation part of 3 for the CRM change, and the re-evaluation of 4. Items 3 (other realism gaps), 5 (partly) and 6 are open.

## Changes
1. `services.predictions` could not be imported first (circular import with `services.metrics`). `metrics` now re-exports the C4 functions lazily via module `__getattr__`. `tests/services/test_imports.py` runs fresh interpreters; the predictions test fails without the fix.
2. `pipelines/synthetic/generate.py` 1a.2 to 1a.3: opportunities are created in a forward stream (rate = demand 9 weeks ahead / win probability, 24-week burn-in clamped to history start). Each draws a latent outcome: won (30%, cycle 14 to 220 days, 25% slip by 30 to 90 days), lost, stale, open. Purchases come from won-intent opportunities closing in the week plus walk-ins (`walk_in_sale_fraction`). A stockout turns the opportunity lost; a different product in stock updates the CRM product to the unit sold. Config keys added (`crm_*`), `lost_opportunities_per_demand` removed. Files: `config/generation/*.json`.
3. `models/holdout.py`: scores a published model, unchanged, on another build.
4. Tests: two CRM realism tests (outcome mix, varied paths, open pipeline does not reveal outcome), a holdout test. Suite: **210 passed, 4 skipped**.

## Actual results
- Validator on interview scale, 3 seeds: 189 pass / 0 fail / 0 warn / 2 skip each (5.5 to 6.6 s). Seed 42 build: 2,009,049 rows.
- Retail sales 45,294 (1a.2: 44,186); opportunities 155,690 (1a.2 stored only ~1.6 per sale).
- Models retrained on 1a.3 seed 42 in a scratch root: risk `risk-logistic-a2237c17d1-d485fe1a`, forecast `forecast-xgboost-a2237c17d1-81e2e444`; 21.9 s. SHAP additivity error 1.8e-15.
- Risk, test (960 rows, 44.9% misses): logistic PR-AUC 0.617 (0.529 to 0.696), ROC 0.662; XGBoost 0.663 / 0.724; trailing rule 0.593; seasonal naive 0.428. Validation-only rule kept logistic.
- Seed 7 holdout: risk PR-AUC 0.528 vs 0.397 prevalence; revenue WAPE 0.244 vs 0.300 seasonal naive.
- Ablation on validation (logistic): 1a.2 all 0.892 / no pipeline 0.766; 1a.3 all 0.736 / no pipeline 0.743 / pipeline only ROC 0.48.

## Why the earlier scores were provisional
1a.2 built a sale's opportunity after deciding the sale, so open pipeline at an origin was nearly the future sales list. The model learned that. 1a.3 removes it; skill falls from PR-AUC 0.816 to 0.617. The 1a.2 numbers must not be quoted.

## Not activated
The shared root's `active.json` still names the 1a.2 build and models. The 1a.3 build and models exist only in the scratch root. Publishing (new build ID, then models for that build, then pointer) waits for independent validation and approval via the lead/Copilot.

## Open
G-01 activity events, G-03 replacement hazard, G-04 purchase cycle and churn, G-06 financing terms, G-07 PTx uptake, G-09 cost tables, G-14 macro path to configuration, G-17 allocation; slip has no expected-close field in the schema; `services/cache.py`; Q-01 profiling charts; commercial models beyond risk and revenue (blocked on those labels); `ML_METHODOLOGY.md` update. Limitation: CRM product is updated at close when the customer switches product.
