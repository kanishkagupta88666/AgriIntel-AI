# Model card: conversion

> **Historical study only.** [Frozen serving results and limits](../ML_REMEDIATION.md) supersede the recommendations below. Risk uses C=1 and threshold 0.4779. Demand uses Poisson. Replacement is review-only. Parts exclude service propensity. Withheld win-back uses historical spend only. Independent approval pending.

> **Synthetic data only.** Nothing here is AGCO or real-market performance. The 2026 test windows and seeds 7 and 2026 had been inspected before this study, so their results are not fresh unseen evidence. **ML Readiness Gate: NOT APPROVED** (independent review pending).

Data `syn-interview-s42-v2.0-3a0ed2a85d`, schema v2.

| item | value |
|---|---|
| Business problem and decision | Which open opportunities are at risk |
| Target / horizon / unit | won within 3 months; open opportunity x quarter end |
| User and output | sales manager: probability |
| Costly error | ignoring a winnable deal |
| Accept when | beats stage-rate rule |
| Abstain or fall back when | no open opportunity |
| served method | random_forest |
| challenger | hist_gbm |
| parameters | {"min_samples_leaf": 100, "max_features": 0.3} |
| calibration | platt |
| rows train / validation / test | 95487 / 41515 / 32436 |
| prevalence | 0.125 / 0.134 / 0.138 |
| validation AP | 0.489 |
| inspected test AP / ROC / Brier / log loss / ECE | 0.4199 / 0.8054 / 0.1001 / 0.3224 / 0.0271 |
| test P@100 / R@100 / lift | 0.807 / 0.055 / 5.886 |
| champion at review capacity (test) TP / FP / FN / TN | 283 / 75 / 4181 / 27897 |
| validation F1 / F2 thresholds | 0.2627 / 0.1219 |
| training seconds / inference ms per 1000 / bytes | 1.95 / 5.52 / 4767452 |

**Applicability at the current origin:** none 10,067, warn 1. Policy: ADR 0005.
**Propensity is not incremental effect.** These scores say how likely an event is, not how much outreach would change it: no outreach outcomes exist, so no lift from contacting anyone is claimed.
**Prohibited uses:** credit, pricing or employment decisions about real people; automatic outreach or stock movement; quoting these metrics as real performance.
**Reproduce:** `python -m models.study.classify conversion`
