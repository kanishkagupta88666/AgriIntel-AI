# Model card: winback

> **Historical study only.** [Frozen serving results and limits](../ML_REMEDIATION.md) supersede the recommendations below. Risk uses C=1 and threshold 0.4779. Demand uses Poisson. Replacement is review-only. Parts exclude service propensity. Withheld win-back uses historical spend only. Independent approval pending.

> **Synthetic data only.** Nothing here is AGCO or real-market performance. The 2026 test windows and seeds 7 and 2026 had been inspected before this study, so their results are not fresh unseen evidence. **ML Readiness Gate: NOT APPROVED** (independent review pending).

Data `syn-interview-s42-v2.0-3a0ed2a85d`, schema v2.

| item | value |
|---|---|
| Business problem and decision | Which inactive customers to review |
| Target / horizon / unit | any transaction within 6 months; eligible inactive customer |
| User and output | account manager: review list |
| Costly error | chasing lost customers |
| Accept when | ranking returns more than random eligible |
| Abstain or fall back when | not eligible; quiet longer than training saw: listed without a likelihood |
| served method | xgboost |
| challenger | random_forest |
| parameters | {"max_depth": 2, "min_child_weight": 20} |
| calibration | platt |
| rows train / validation / test | 3317 / 3962 / 3223 |
| prevalence | 0.395 / 0.316 / 0.257 |
| validation AP | 0.568 |
| inspected test AP / ROC / Brier / log loss / ECE | 0.5266 / 0.7834 / 0.1554 / 0.4700 / 0.0269 |
| test P@100 / R@100 / lift | 0.655 / 0.158 / 2.549 |
| champion at review capacity (test) TP / FP / FN / TN | 111 / 55 / 718 / 2339 |
| validation F1 / F2 thresholds | 0.2917 / 0.1472 |
| training seconds / inference ms per 1000 / bytes | 0.07 / 1.12 / 227001 |

**Applicability at the current origin:** none 1,399, withhold 444. Policy: ADR 0005.
**Propensity is not incremental effect.** These scores say how likely an event is, not how much outreach would change it: no outreach outcomes exist, so no lift from contacting anyone is claimed.
**Prohibited uses:** credit, pricing or employment decisions about real people; automatic outreach or stock movement; quoting these metrics as real performance.
**Reproduce:** `python -m models.study.classify winback`
