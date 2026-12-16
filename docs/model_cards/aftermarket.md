# Model card: aftermarket

> **Historical study only.** [Frozen serving results and limits](../ML_REMEDIATION.md) supersede the recommendations below. Risk uses C=1 and threshold 0.4779. Demand uses Poisson. Replacement is review-only. Parts exclude service propensity. Withheld win-back uses historical spend only. Independent approval pending.

> **Synthetic data only.** Nothing here is AGCO or real-market performance. The 2026 test windows and seeds 7 and 2026 had been inspected before this study, so their results are not fresh unseen evidence. **ML Readiness Gate: NOT APPROVED** (independent review pending).

Data `syn-interview-s42-v2.0-3a0ed2a85d`, schema v2.

| item | value |
|---|---|
| Business problem and decision | Who to contact for aftermarket |
| Target / horizon / unit | parts line within 3 months; owning customer |
| User and output | parts manager: ranked list |
| Costly error | wasted outreach |
| Accept when | beats trailing-spend rule |
| Abstain or fall back when | no owned unit |
| served method | hist_gbm |
| challenger | xgboost |
| parameters | {"max_leaf_nodes": 7, "min_samples_leaf": 20} |
| calibration | raw |
| rows train / validation / test | 95262 / 49240 / 37673 |
| prevalence | 0.516 / 0.516 / 0.515 |
| validation AP | 0.791 |
| inspected test AP / ROC / Brier / log loss / ECE | 0.8024 / 0.7946 / 0.1847 / 0.5466 / 0.0092 |
| test P@200 / R@200 / lift | 0.978 / 0.030 / 1.902 |
| champion at review capacity (test) TP / FP / FN / TN | 803 / 22 / 18591 / 18257 |
| validation F1 / F2 thresholds | 0.3567 / 0.1569 |
| training seconds / inference ms per 1000 / bytes | 1.53 / 2.56 / 236288 |

**Applicability at the current origin:** none 11,434, warn 1,252. Policy: ADR 0005.
**Propensity is not incremental effect.** These scores say how likely an event is, not how much outreach would change it: no outreach outcomes exist, so no lift from contacting anyone is claimed.
**Prohibited uses:** credit, pricing or employment decisions about real people; automatic outreach or stock movement; quoting these metrics as real performance.
**Reproduce:** `python -m models.study.classify aftermarket`
