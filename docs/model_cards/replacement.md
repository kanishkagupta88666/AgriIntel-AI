# Model card: replacement

> **Historical study only.** [Frozen serving results and limits](../ML_REMEDIATION.md) supersede the recommendations below. Risk uses C=1 and threshold 0.4779. Demand uses Poisson. Replacement is review-only. Parts exclude service propensity. Withheld win-back uses historical spend only. Independent approval pending.

> **Synthetic data only.** Nothing here is AGCO or real-market performance. The 2026 test windows and seeds 7 and 2026 had been inspected before this study, so their results are not fresh unseen evidence. **ML Readiness Gate: NOT APPROVED** (independent review pending).

Data `syn-interview-s42-v2.0-3a0ed2a85d`, schema v2.

| item | value |
|---|---|
| Business problem and decision | Who may buy the same family again |
| Target / horizon / unit | purchase within 6 months; customer x owned family |
| User and output | sales: ranked prospects |
| Costly error | wasted visit on expensive equipment |
| Accept when | beats age-and-hours rule at review capacity |
| Abstain or fall back when | product not yet launched: no family |
| served method | random_forest |
| challenger | hist_gbm |
| parameters | {"min_samples_leaf": 100, "max_features": 0.3} |
| calibration | platt |
| rows train / validation / test | 222423 / 101798 / 70401 |
| prevalence | 0.096 / 0.087 / 0.091 |
| validation AP | 0.400 |
| inspected test AP / ROC / Brier / log loss / ECE | 0.4212 / 0.8428 / 0.0656 / 0.2295 / 0.0042 |
| test P@100 / R@100 / lift | 0.860 / 0.027 / 9.449 |
| champion at review capacity (test) TP / FP / FN / TN | 178 / 31 / 6236 / 63956 |
| validation F1 / F2 thresholds | 0.2203 / 0.1177 |
| training seconds / inference ms per 1000 / bytes | 5.38 / 5.21 / 6159204 |

**Applicability at the current origin:** none 32,749, warn 3,366. Policy: ADR 0005.
**Propensity is not incremental effect.** These scores say how likely an event is, not how much outreach would change it: no outreach outcomes exist, so no lift from contacting anyone is claimed.
**Prohibited uses:** credit, pricing or employment decisions about real people; automatic outreach or stock movement; quoting these metrics as real performance.
**Reproduce:** `python -m models.study.classify replacement`
