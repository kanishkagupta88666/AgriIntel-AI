# Model card: risk

> **Historical study only.** [Frozen serving results and limits](../ML_REMEDIATION.md) supersede the recommendations below. Risk uses C=1 and threshold 0.4779. Demand uses Poisson. Replacement is review-only. Parts exclude service propensity. Withheld win-back uses historical spend only. Independent approval pending.

> **Synthetic data only.** Nothing here is AGCO or real-market performance. The 2026 test windows and seeds 7 and 2026 had been inspected before this study, so their results are not fresh unseen evidence. **ML Readiness Gate: NOT APPROVED** (independent review pending).

Data `syn-interview-s42-v2.0-3a0ed2a85d`, schema v2.

| item | value |
|---|---|
| Business problem and decision | Which dealers will miss retail target; where to spend a manager's week |
| Target / horizon / unit | miss of 3-month retail target; dealer x month end |
| User and output | sales director: calibrated probability, ranked list |
| Costly error | missed risk on a large dealer |
| Accept when | beats rule baselines on validation; calibrated |
| Abstain or fall back when | no usable target: insufficient_evidence |
| served method | logistic |
| challenger | xgboost |
| parameters | {"C": 0.1, "class_weight": null} |
| calibration | platt |
| rows train / validation / test | 2280 / 1200 / 960 |
| prevalence | 0.684 / 0.588 / 0.445 |
| validation AP | 0.822 |
| inspected test AP / ROC / Brier / log loss / ECE | 0.7277 / 0.7607 / 0.2004 / 0.5810 / 0.0682 |
| test P@10 / R@10 / lift | 0.900 / 0.170 / 2.037 |
| champion at review capacity (test) TP / FP / FN / TN | 53 / 3 / 374 / 530 |
| validation F1 / F2 thresholds | 0.4150 / 0.1047 |
| training seconds / inference ms per 1000 / bytes | 0.03 / 3.95 / 6972 |

**Applicability at the current origin:** none 107, warn 13. Policy: ADR 0005.

**Prohibited uses:** credit, pricing or employment decisions about real people; automatic outreach or stock movement; quoting these metrics as real performance.
**Reproduce:** `python -m models.study.classify risk`
