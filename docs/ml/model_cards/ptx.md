# Model card: ptx

> **Historical study only.** [Frozen serving results and limits](../ML_REMEDIATION.md) supersede the recommendations below. Risk uses C=1 and threshold 0.4779. Demand uses Poisson. Replacement is review-only. Parts exclude service propensity. Withheld win-back uses historical spend only. Independent approval pending.

> **Synthetic data only.** Nothing here is AGCO or real-market performance. The 2026 test windows and seeds 7 and 2026 had been inspected before this study, so their results are not fresh unseen evidence. **ML Readiness Gate: NOT APPROVED** (independent review pending).

Data `syn-interview-s42-v2.0-3a0ed2a85d`, schema v2.

| item | value |
|---|---|
| Business problem and decision | Which compatible upgrade to offer |
| Target / horizon / unit | upgrade bought for the unit within 3 months |
| User and output | specialist: eligible opportunities |
| Costly error | recommending an incompatible product |
| Accept when | eligibility exact; a propensity only if precision is useful |
| Abstain or fall back when | compatibility unknown or incompatible |
| served method | rule: popularity x prior upgrades |
| challenger | xgboost |
| parameters | "rule, no parameters" |
| calibration | platt |
| rows train / validation / test | 48548 / 520752 / 415484 |
| prevalence | 0.052 / 0.003 / 0.003 |
| validation AP | 0.005 |
| inspected test AP / ROC / Brier / log loss / ECE | 0.0050 / 0.6021 / 0.0033 / 0.0219 / 0.0004 |
| test P@100 / R@100 / lift | 0.013 / 0.003 / 4.182 |
| champion at review capacity (test) TP / FP / FN / TN | 5 / 335 / 1364 / 413780 |
| validation F1 / F2 thresholds | 0.0094 / 0.0087 |
| training seconds / inference ms per 1000 / bytes | n/a / n/a / n/a |

**Applicability at the current origin:** none 97,224, warn 46,445. Policy: ADR 0005.
**Propensity is not incremental effect.** These scores say how likely an event is, not how much outreach would change it: no outreach outcomes exist, so no lift from contacting anyone is claimed.
**Prohibited uses:** credit, pricing or employment decisions about real people; automatic outreach or stock movement; quoting these metrics as real performance.
**Reproduce:** `python -m models.study.classify ptx`
