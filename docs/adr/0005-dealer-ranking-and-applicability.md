# ADR 0005: dealer ranking views and model applicability

Date: 2026-12-16. Status: decided by the owner (ranking); implemented by Agent 1, awaiting independent review. Synthetic data.

## Ranking
- The ordering score for financial risk is **expected shortfall**, not multiplied by miss probability, urgency or actionability.
- Expected shortfall is **provisional**: an ordering score, not a validated monetary exposure. Money is shown as **projected shortfall**, max(target - forecast, 0).
- Two views: `rank_risks` (highest financial risk) and `rank_priorities` (actionable queue: queue status, then the same score). Urgency and actionability are shown as review criteria. Every action needs a person's approval.
- Preserved experiment (`artifacts`/`study/operations.json`, priority-1.0 = score x urgency x actionability weights): validation capture@3 0.788 against 0.809 for expected shortfall alone; test 0.865 against 0.865. `rank_priorities(weighted=True)` reproduces it.

## Applicability
Training envelope (0.5th to 99.5th percentile per feature), extremity score summed over features, threshold = validation 99th percentile with a floor of 0.5 envelope widths (assumption). A value merely beyond the training range is `drift`, information only.

| Status | Risk probability | Forecasts | Rankers |
| --- | --- | --- | --- |
| invalid input, domain violation, missing required | withhold | fallback | withhold |
| unseen category | withhold | fallback | warn |
| material out-of-distribution | warn | warn | warn; **win-back: withhold** |

Why material shift mostly warns: on flagged rows the revenue model still beat its fallback (validation WAPE 0.147 against 0.228, 6 rows), and parts and replacement stayed calibrated (predicted 0.72 against 0.71 observed; 0.33 against 0.32). Win-back ranking degraded (AP 0.19 against 0.57, 40 rows), so its probability is withheld. Flagged samples for risk and revenue are very small: the evidence is weak there.

C4 note for the integration lead: `rank_risks` was "ordered by exposure"; its order is now expected shortfall. Columns are unchanged; `expected_shortfall_usd` is labelled a provisional score and no longer emits monetary evidence.
