# Session: P0.3 comprehensive ML evaluation

- **Session ID / date:** p03-ml-readiness, 2026-12-16
- **Agent / branch:** Agent 1 (data engineering and ML), `feat/data-engineering`
- **Objective:** compare candidates for every analytical capability, investigate weak results, decide dispositions, report and package for independent review. **ML Readiness Gate: NOT APPROVED.**

## Implementation and folder responsibilities
| Path | Purpose |
| --- | --- |
| `models/study/` | `tasks.py` panels, rules and feature groups; `classify.py`, `forecast.py`, `ops_study.py` experiments; `catalog.py`, `documents.py`, `report.py` reporting; `package.py` candidate package |
| `pipelines/gold/marts.py` | versioned marts beside the warehouse, reconciled with independent SQL |
| `services/opportunities.py` | `explain_score`; win-back ranked by likelihood of return; PTx eligibility only |
| `models/opportunity_run.py` | serves the study's champions, with exceptions in `config/models.json` `serving` |

## Design decisions
Champion = simplest candidate not significantly below the best validation AP (paired cluster bootstrap); forecasts by lowest validation WAPE. PTx: no propensity. Replacement: model, not the rule (rule has no lift for customers without an open quote). Priority ranking left unchanged and marked Provisional: the measured alternative is the owner's decision. Test windows and seeds 7/2026 had been inspected earlier; choices use training and validation data only.

## Data, partitions, evidence
Approved builds only; none modified. Splits: train 2022-2024, validation 2025, test 2026, crossing outcome windows purged. Row counts per task and split are in the evaluation report and `study/<task>.json`. `active.json` unchanged.

## Insights
T-48 to T-52 in the register. Results and dispositions: `docs/ml/MODEL_SELECTION_REPORT.md`.

## Incidents and failed experiments
- First ranker run used units of not-yet-launched products (truncation invariance failed on three builders). Fixed; leaked bundle deleted; no number quoted. Guard tests in `tests/ml/test_launch_dates.py`.
- The study's champion models were trained after that fix; the served opportunity bundle was rebuilt after it too.
- The report first contained `NaN` in five figure specs (blank in a browser); fixed and re-checked.

## Drift
Train to test PSI is large for some inputs (risk `fin_offer_rate_90d` 7.9, PTx `upgrade_popularity` 3.2, win-back `days_since_parts` 1.1); up to 54% of win-back test rows have a value outside the training range, as expected for features that accumulate with time. Serving has no out-of-distribution abstention (open item). `python -m models.study.drift`.

## Commands
`python -m models.study.classify` / `forecast` / `ops_study --scenarios <dir>`; `python -m models.opportunity_run`; `python -m pipelines.gold.marts --root <preview>`; `python -m models.evaluate_candidates`; `python -m models.evaluate_opportunities`; `python -m models.study.documents`; `python -m models.study.report`; `python -m models.study.package`.

## Test results
`pytest tests -q -rxs`: 321 passed, 4 skipped (public files not downloaded); one explainability test added afterwards, `tests/services` 45 passed. `uv pip check`: compatible. Report: 181 figures pass Plotly schema validation and the page script passes `node --check`. **Not visually rendered in a browser** (local files are blocked for the browser tool).

## Limitations and blockers
See `docs/ml/MODEL_SELECTION_REPORT.md` "Limitations and open items".

## Requests for Copilot (integration lead)
1. Independent review of dispositions, leakage and package (`python -m models.study.package --verify <dir>`; digest anchored in `artifacts/evaluation/ml/v2/package_digest.json`).
2. Contracts for `rank_priorities`, `forecast_demand`, `compare_dealers`, `get_crm_stage_metrics`, the `services/opportunities` functions including `explain_score`, and pointer fields `demand_model_id`, `opportunity_bundle_id`.
3. A sealed confirmation protocol: new, separately versioned stress builds (rate shock, supply constraint, weak demand, boom/downturn, launches, missing public data) with injected anomalies on unseen seeds, generated and held by the lead; frozen package scored once.
4. Lock-file decision on `lightgbm`, `statsmodels`, `lifelines`.
5. Generator fix for T-44 in a later data version; checksum `PACKAGE_MANIFEST.json` in the next data packages.
6. docs/project/PROGRESS.md and CHANGELOG.md reconciliation.

## README updates
Status table row; section 10 measured note.

## Next steps
Independent review; no publication or activation before approval.
