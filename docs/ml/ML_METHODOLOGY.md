# ML methodology — AgriIntel AI (v0.1, pre-data)

> **Historical record.** Sections 1 to 10 are the original design. Sections 11 to 14 hold measured results. The served opportunity bundle and frozen results are in the [independent review](ML_READINESS_INDEPENDENT.md). Current state: [final handover](../handover/FINAL_PROJECT_HANDOVER.md).

Status: **design only**. No model has been trained and no metric exists yet; training waits for a
dataset that passes `python -m validation.run` (see `VALIDATION_FRAMEWORK.md`). All modeled
commercial data is **synthetic**; good scores on it show the pipeline works. They are not external
business validation. Public market series (Agent 3) are real but national/state-level.
Owner: Agent 2 (ML and independent validation). The shared spec files are not modified;
conflicts with them are listed in `DATA_CONTRACT_REVIEW.md`.

## 1. Common temporal protocol

- **Data window:** 2022-01-01 .. 2026-10-31 (complete months only). **Prediction origin**
  (`as_of`) = month-end; features use only information available at end of `as_of`.
- **Outcome window** for horizon *h* months = (`as_of`, end of month `as_of`+*h*], i.e. complete
  calendar months. Implemented in `validation/leakage.py::assign_split`.
- **Partitions (by outcome window, not by origin):** train = window inside 2022-01-01..2024-12-31,
  validation = inside 2025, test = inside 2026-01-01..2026-10-31. Windows crossing a boundary are
  **purged**; windows ending after 2026-10-31 are **unlabeled** (never trained or scored);
  origin 2026-10-31 is **inference** and is reported separately from the backtest.
- **Feature history:** features may use data from earlier partitions; this is not leakage,
  because those observations were already known at the origin. Labels may not cross partitions.
- **Point-in-time rules:** every gold feature builder must pass
  `check_truncation_invariance` (recompute from tables truncated at `as_of`; any difference =
  leakage), `check_feature_label_separation`, `check_label_windows` and, for dealer risk,
  `check_targets_known_at_origin`. Ownership `end_date`, eventual CRM stage, shipments not yet
  received, unplanned targets and market observations with unknown `available_on` are invisible at
  `as_of`.
- **Protocol per model:** fit on train → select hyperparameters/calibrator on validation → evaluate
  **once** on test with the train-fitted model and validation-fitted calibrator → report. After
  the test report, refit on train+validation with frozen hyperparameters for inference at
  2026-10-31.
- **Uncertainty:** consecutive monthly origins overlap and rows of the same dealer/customer are
  correlated, so 95% CIs use a **cluster bootstrap over dealers** (customers for customer models),
  1,000 resamples, seed 42. A "better" model must win on the primary metric with a paired
  bootstrap CI for the difference excluding 0; otherwise the simpler model is preferred.
- **Reporting:** prevalence and row counts per split, metric with CI, both models on identical rows.
  No metric is reported without its split and row count.

Origin counts computed with `assign_split` (monthly origins unless noted):

| Horizon | First origin | Train origins | Validation | Test | Purged | Unlabeled |
|---|---|---|---|---|---|---|
| 3 months (risk, aftermarket) | 2023-03-31 | 19 (2023-03..2024-09) | 10 (2024-12..2025-09) | 8 (2025-12..2026-07) | 4 | 2 (+1 inference) |
| 1 month (demand h=1, by target month) | 2023-01-31 | 23 | 12 | 10 | 0 | 0 |
| 6 months (replacement, win-back eval) | 2022-12-31 | 19 (2022-12..2024-06) | 7 (2024-12..2025-06) | 5 (2025-12..2026-04) | 10 | 5 |
| 12 months | 2022-12-31 | 13 | **1** | **0** | 21 | 11 |

A 12-month horizon cannot be tested under the plan's calendar-year partitions (see review item
P3); 12-month labels are therefore not used for any supervised model.

## 2. Dealer sales risk — Logistic Regression vs XGBoost

- **Unit:** dealer × month-end origin. Expected ≈120 dealers × (19/10/8) origins ≈ 2,280 / 1,200 /
  960 rows (planning arithmetic, not a measurement).
- **Target (spec):** `label_miss_3m` = 1 if Σ retail revenue in the next 3 complete months <
  Σ matching planned retail target for the same dealer, families and months; null if the target sum
  is 0 or any window month lacks targets (per spec "null if target zero or unavailable"); rows with
  null label excluded. Revenue = Σ `retail_usd` at the grain of `target_retail_usd` (basis to be
  declared, R9). Rows where any window target was planned after `as_of` are excluded and counted
  (`check_targets_known_at_origin`).
- **Features (all ≤ as_of):** retail revenue and units trailing 1/3/6/12 months; YoY change of
  trailing 3 months; trailing 3/6/12-month attainment; next-3-month planned target (known at origin);
  **seasonal-naive attainment** = same 3 months last year revenue / next-3-month target;
  next-3-month target / trailing-12 revenue; open pipeline at as_of (count and quoted value by
  stage, from events ≤ as_of); 12-month quote→won conversion on opportunities resolved ≤ as_of;
  stock units, units aged >180/>365 days, units with floor-plan expiry ≤60 days; months-of-supply
  **proxy** (stock / trailing-12-month average monthly units, labeled proxy); trailing service and
  parts revenue; dealer static (territory, size_band, capacity, brand count, tenure); calendar
  month of origin; public market series only with verified `available_on ≤ as_of`, flagged
  `source_kind=public`; synthetic macro scenario columns only if flagged `source_kind=synthetic`.
  Never: generator latent variables, realized future market values, anything in the label window.
- **Models:** (a) Logistic Regression: median imputation + missing indicators, standardization,
  one-hot categoricals, L2, C ∈ {0.01, 0.1, 1, 10}. (b) XGBoost `hist` (fallback sklearn
  `HistGradientBoostingClassifier` if XGBoost/libomp fails on the Mac, labeled as such): depth
  {2,3,4}, learning rate 0.05, ≤500 trees with early stopping on validation log-loss, min_child_weight
  {1,5}, subsample 0.8. No resampling. Calibration: Platt (and isotonic if validation positives
  ≥ 200), fit on validation predictions.
- **Baselines also reported:** prevalence; rule "seasonal-naive attainment < 1".
- **Metrics:** primary PR-AUC; ROC-AUC; Brier score and 10-bin reliability table (calibrated
  probabilities); precision@10 dealers per origin averaged over test origins (the regional-director
  use case), lift over prevalence. Selection metric: validation PR-AUC.

## 3. Equipment demand — LightGBM vs seasonal naive

- **Grain:** primary territory × product_family × month (≈5 × 6 = 30 series); secondary dealer ×
  family (sparse/intermittent; reported but not the selection basis). Aggregates are built from
  units first, then summed — never averaged ratios.
- **Target:** retail units in target month m = origin + h, h ∈ {1, 2, 3}; direct strategy (one model
  with `h` as a feature, features fixed at origin). Rows are assigned to partitions by **target
  month**; identical (series, target month, h) rows for both methods.
- **Seasonal naive:** ŷ(m) = y(m − 12). First origin 2023-01-31 so every lag-12 exists.
- **LightGBM features (≤ origin):** y lags 1, 2, 3, 6, 12 relative to origin; y(m−12) (seasonal
  lag of target month, known for h ≤ 12); rolling mean 3/6/12 ending at origin; month-of-year of
  target; h; family; territory; open pipeline units for that family/territory at origin; stock
  units at origin; public market values with `available_on ≤ origin`. Objective Poisson
  (Tweedie if over-dispersed on validation), early stopping on validation.
- **Metrics:** WAPE = Σ|y−ŷ| / Σy (primary, per h and pooled), MAE, bias = Σ(ŷ−y)/Σy,
  MASE vs seasonal naive. **Intervals:** empirical 10th/90th residual quantiles per h and family
  from validation; report test coverage of the 80% interval. Dealer-level forecasts reconciled
  bottom-up; report the territory WAPE of summed dealer forecasts vs the territory model.
- **Months of supply:** only h ≤ 3 is modeled, so MoS uses stock / (mean of h1..h3 forecast) and is
  labeled **"MoS proxy (3-month forward)"**; zero forecast ⇒ undefined.

## 4. Equipment replacement propensity

- **Unit:** customer × product_family owned × monthly origin (customers owning ≥1 unit of the
  family at as_of).
- **Label:** `label_replace_6m` = new retail purchase by the customer of the same family in
  (as_of, as_of + 6 months]. If the generator provides trade-in/disposition links (R12), a strict
  variant also requires disposal of an owned unit within ±90 days; report which definition is used.
  Horizon reduced from the contract's suggested 12 months because 12 months yields no test
  origins (table above).
- **Features:** count, max and mean age of owned units in the family (from `manufactured_on`),
  latest engine hours ≤ as_of and hours/year, service visits and labor 12m, parts spend 12m,
  months since last whole-good purchase, prior purchase count, open opportunity for the family at
  as_of (stage at as_of only), acres, crop_segment, home dealer territory.
- **Gate:** model only if train positives ≥ 200 and validation and test positives ≥ 50 each;
  otherwise publish the rule score only (spec: "propensity model if adequate labels").
- **Models:** rule baseline (age × hours percentile score, fixed a priori), logistic,
  gradient boosting (same pipeline as §2). Metrics: PR-AUC, precision@K (K = 100 customers per
  origin), lift, calibration.

## 5. Aftermarket purchase propensity

- **Unit:** customer × monthly origin, customers with ≥1 owned unit.
- **Label:** `label_parts_3m` = any `parts_transaction` with net_usd > 0 in (as_of, as_of + 3 months].
  If validation prevalence > 70% (uninformative), switch to "parts spend ≥ customer's trailing
  12-month median quarterly spend" and report the change.
- **Features:** days since last parts and service, parts spend/frequency 3/12 months, service due
  signal = hours since last service relative to the declared service interval (R13), fleet size and
  age, month of year, acres, crop_segment.
- **Baseline:** recency-frequency-monetary rule. Model: logistic vs gradient boosting; same metrics
  as §4 with K = 200.

## 6. Precision agriculture opportunity scoring

- **Eligibility gate (deterministic):** customer owns a base product with
  `product_compatibility.status = 'compatible'` for the upgrade and has not bought it; status
  `unknown` ⇒ **abstain** (no score, reason "compatibility unknown"); `incompatible` ⇒ excluded.
- **Score:** if a labeled upgrade-purchase table exists (R11) and the §4 positive gate is met, a
  3-month propensity model (logistic vs gradient boosting); otherwise an explicitly labeled
  **heuristic score** = mean of percentile ranks of acres, fleet age suitability, 12-month
  engagement (service+parts+CRM), with weights fixed before looking at outcomes.
- **Value:** potential gross transaction value = simulated upgrade list price × eligible units, or
  probability-weighted value only when a validated model exists; never "incremental revenue".
- **Circularity warning:** if the generator draws upgrade purchases from the same heuristic, any
  evaluation is circular; the generator must document its upgrade mechanism (R11).

## 7. Customer win-back scoring (rule-based, per spec)

- **Eligible at as_of:** months since last transaction (retail, service, parts) ≥ 12 and
  inactivity ratio ≥ 1.5, where inactivity ratio = months since last transaction / customer's median
  inter-transaction gap (segment median if < 2 prior transactions).
- **Score** (weights fixed a priori): min(inactivity ratio, 4) × log(1 + prior 36-month value) ×
  (1.25 if a CRM opportunity was created in the last 24 months else 1).
- **Retrospective check, no fitting:** label = any transaction in next 6 months; report
  precision@K and lift vs random and vs recency-only ranking on validation and test origins.

## 8. SHAP explanations

- XGBoost: `shap.TreeExplainer` on the **uncalibrated log-odds margin**; background = 200 training
  rows sampled with seed 42. Logistic: exact linear attributions coef × (x − background mean) on the
  standardized design (equivalent to `LinearExplainer`, interventional).
- Calibration is monotone, so attributions explain ranking/log-odds, not the calibrated
  probability; the UI must say so.
- Outputs: global mean |SHAP| on test; local top-5 signed contributions per dealer at the
  inference origin, each linked to its feature value and evidence ID.
- Tests: additivity (Σ SHAP + base = margin within 1e-4), determinism for fixed seed, top-feature
  stability across 5 bootstrap refits reported. Attributions describe the model on synthetic data
  and are **not causal** explanations.
- If SHAP is incompatible with the installed XGBoost version, use XGBoost `pred_contribs` (TreeSHAP)
  and label the method name accordingly.

## 9. Inventory optimization (redistribution)

- **Scope:** same `product_id` only (exact compatible product); dealers must carry the brand
  (`dealer_brand`).
- **Inputs at as_of:** stock s_i, units on order (if available), 3-month demand forecast f_i
  from §3 dealer×family scaled to product by trailing product mix (labeled), cover target C months
  (default 3, user-adjustable), safety units, transfer cost c_ij = fixed + per-mile × distance
  (synthetic cost assumptions; distance needs dealer coordinates, R14).
- **Model:** surplus_i = max(0, s_i − ⌈C·f_i⌉ − safety_i); deficit_j = max(0, ⌈C·f_j⌉ − s_j).
  Integer x_ij ≥ 0; Σ_j x_ij ≤ surplus_i; Σ_i x_ij ≤ deficit_j; optional max transfers per dealer.
  Maximize Σ (v · x_ij − c_ij · x_ij) where v = per-unit value of covered expected demand
  (assumed margin, labeled). Solve with `scipy.optimize.milp` (HiGHS); greedy baseline.
- **Unit selection:** move oldest eligible units first (aging/floor-plan exposure reported).
- **Verification (no counterfactual sales claims):** hand-solved 3-dealer instance test; integrality
  and constraint satisfaction; objective ≥ greedy; transfer value reported as inventory moved,
  never as sales revenue.

## 10. What is deliberately not done yet

No training, tuning or feature tables until a validated dataset exists; no dependency additions for
ML libraries (XGBoost, LightGBM, SHAP, scikit-learn, SciPy) until their Mac arm64 compatibility is
checked in the project venv at the modeling gate.

## 11. Measured results on schema v2 (2026-12-16, synthetic data)

Build `syn-interview-s42-v2.0-3a0ed2a85d`; test = outcome windows in 2026. Selection used validation only. Sections 1 to 10 are the design; where they differ, this section says what was built (demand is XGBoost, not LightGBM).

| Model | Validation | Test | Baseline on test | Seed 7 / seed 2026 test (frozen model) |
|---|---|---|---|---|
| Dealer miss risk, logistic (XGBoost lost) | PR-AUC 0.829 vs XGB 0.769 | PR-AUC 0.735 (95% CI 0.660 to 0.802), ROC 0.770, precision 0.622, recall 0.756, precision@10 0.912, Brier 0.196; prevalence 0.445 | trailing-attainment rule PR-AUC 0.562 | PR-AUC 0.734 / 0.774 (prevalence 0.414 / 0.503) |
| Dealer 3-month retail revenue, XGBoost | WAPE 0.215 vs naive 0.328 | WAPE 0.223, MAE USD 1.03M, bias -6.2%, 80% interval coverage 0.788 | seasonal naive 0.332, trailing-12m 0.276 | WAPE 0.236 / 0.205 |
| Territory x family demand units, XGBoost | WAPE 0.158 vs trailing-12m 0.218 | WAPE 0.170, MAE 3.5 units, coverage 0.750 | seasonal naive 0.222 | WAPE 0.188 / 0.177, coverage 0.722 / 0.746 |

Risk probabilities (Platt, fitted on validation) rise monotonically across test deciles except bin 7, and run above the observed rate in most bins. Demand intervals under-cover (0.75 against 0.80).

**Ablations (validation only).** Risk PR-AUC 0.829; without targets 0.766, without CRM pipeline 0.786, without all v2 columns 0.826, without inventory 0.832, without service and parts 0.831. So v2 columns add little and inventory and aftermarket columns add nothing measurable to this label. Demand WAPE 0.159; without CRM pipeline 0.174, other groups within 0.003.

**Ranking backtest (8 test origins).** Share of the best achievable realized shortfall captured. Top 3: priority-1.0 0.865, expected shortfall 0.865, projected shortfall 0.865, probability 0.779, random 0.154. Top 10: priority-1.0 0.712, expected 0.712, projected 0.721, probability 0.700, random 0.219. The urgency and actionability weights add no measured capture; they stay as a documented business rule, not an accuracy claim.

**Performance (Apple M4).** Panel 17.7 s, risk and revenue training 35 s, demand 1.6 s, peak RSS 930 MB (evidence run 1.33 GB). Service p95 uncached 10 to 24 ms, cache hit under 6 ms; risk inference 1.5 ms for 120 dealers. Evidence: `artifacts/evaluation/ml/v2/`.

## 12. Opportunity, operations and market results (2026-12-16, synthetic data)

Quarter-end origins; test = 2026 outcome windows; selection by validation PR-AUC among a rule, logistic regression and XGBoost. Lift and precision are means over test origins. Bundle `opportunity-bundle-3a0ed2a85d-4d3e3b51`; evidence `artifacts/evaluation/ml/v2/opportunity_report.json`, `opportunity_robustness.json`, `anomaly_evaluation.json`.

| Task (K) | Chosen | Test PR-AUC (prevalence) | precision@K / lift | Rule on test: PR-AUC, precision@K | Seed 7 / 2026 PR-AUC, frozen |
|---|---|---|---|---|---|
| Replacement, 6 months (100) | XGBoost | 0.425 (0.091) | 0.855 / 9.4 | 0.349, 0.870 | 0.439 / 0.439 |
| Parts purchase, 3 months (200) | XGBoost | 0.803 (0.515) | 0.978 / 1.9 | 0.729, 0.902 | 0.803 / 0.801 |
| PTx cross-sell, 3 months (100) | logistic | 0.008 (0.0033) | 0.013 / 4.0 | 0.005, 0.013 | 0.008 / 0.008 |
| CRM conversion, 3 months (100) | XGBoost | 0.423 (0.138) | 0.783 / 5.7 | 0.247, 0.467 | 0.432 / 0.438 |

- **Replacement:** the model ranks better overall, but the age-and-hours rule is as good in the top 100.
- **PTx:** the simulator gives almost no purchase signal. Ranking is better than random but 99% of top-ranked pairs do not buy. Eligibility is exact on all three seeds: 141k to 145k scored pairs, 0 not compatible, 0 already bought, every later purchase on a scored unit was eligible. Training kept 5% of negatives; validation and test use every row; probabilities are recalibrated on the full validation set.
- **Win-back (rule):** 36% of eligible customers transact again within 6 months (seed 7: 35%, 2026: 36%); the top 100 by score return **less** often (32%, 34%, 32%). The score orders by value and silence, not likelihood of return.
- **Anomaly (S7):** the first rule used same-month revenue against the dealer's own history. Injected demand appears as a lead spike or collapse two months earlier, while sales smear over later months. The new rule tests monthly lead counts against the dealer's trailing share of the month's total, threshold 3.5 fixed before scoring. A flag matches an injection 1 to 3 months ahead.

| Scenario | Lead rule recall / precision / false alerts per month | Revenue rule |
|---|---|---|
| Seed 42 (design: the signal was chosen here) | 2/3, 0.13, 0.30 | 1/3, 0.02, 1.14 |
| Seed 7 (held out) | 3/5, 0.15, 0.41 | 1/5, 0.02, 1.56 |
| Seed 2026 (held out) | 4/5, 0.16, 0.51 | 0/5, 0.00, 1.46 |

On the approved candidates it raises 0.26 to 0.52 flags per month. Precision is low: flags are triage prompts.
- **Trades:** 140 / 116 / 151 proposed moves on seeds 42 / 7 / 2026, 0 violations of single use, donor ownership, donor need, receiver shortfall, brand or positive benefit (independent re-check). The USD 4.7M expected benefit (seed 42) rests on assumed distances, carrying rate and sale likelihood; it is not a measured saving.
- **Allocation (seed 42):** 179 dealer-family rows short, 17 surplus, 501 balanced.
- **Scenarios:** elasticities (price -1.2, rate -0.05 per point) are assumptions in `config/models.json`; outputs are `scenario_estimate` evidence.
- **Performance:** bundle build 52 s, peak RSS 1.8 GB; batch scoring 8 to 55 ms per task; uncached services p50 8 to 23 ms.
- **Not done:** ablations cover risk and demand only; no SHAP per prediction for the rankers (global mean TreeSHAP of the XGBoost variant is in the report, including for PTx where logistic was chosen); no competitor or public market data in the approved dataset.

## 14. Ranking views and applicability (2026-12-16)

Supersedes the priority rule described earlier in this document. Dealer ranking, the applicability statuses, thresholds, actions and their evidence are recorded in [ADR 0005](../architecture/adr/0005-dealer-ranking-and-applicability.md); measured coverage is in [the evaluation report](ML_EVALUATION_REPORT.md). No model was retrained.
