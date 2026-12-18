"""Metrics, calibration and dealer-cluster bootstrap (docs/ml/ML_METHODOLOGY.md section 1).

Accuracy alone is never reported. Undefined values (a metric that needs both classes, a WAPE with zero actuals)
are NaN, not 0.
"""
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score


def wape(y, p) -> float:
    y, p = np.asarray(y, float), np.asarray(p, float)
    d = np.abs(y).sum()
    return float(np.abs(y - p).sum() / d) if d > 0 else float("nan")


def mae(y, p) -> float:
    return float(np.mean(np.abs(np.asarray(y, float) - np.asarray(p, float))))


def bias(y, p) -> float:
    y, p = np.asarray(y, float), np.asarray(p, float)
    d = np.abs(y).sum()
    return float((p - y).sum() / d) if d > 0 else float("nan")


def classification_metrics(y, score, threshold: float) -> dict:
    y, s = np.asarray(y, int), np.asarray(score, float)
    both = len(np.unique(y)) == 2
    flagged = s >= threshold
    tp = int((flagged & (y == 1)).sum())
    return {"n": int(len(y)), "positives": int(y.sum()), "prevalence": float(y.mean()),
            "pr_auc": float(average_precision_score(y, s)) if both else float("nan"),
            "roc_auc": float(roc_auc_score(y, s)) if both else float("nan"),
            "brier": float(np.mean((s - y) ** 2)), "threshold": float(threshold),
            "precision": tp / flagged.sum() if flagged.any() else float("nan"),
            "recall": tp / y.sum() if y.sum() else float("nan")}


def precision_at_k(df: pd.DataFrame, y: str, score: str, origin: str, k: int) -> float:
    """Mean over origins of the share of true positives among the k highest scores of that origin."""
    vals = [g.nlargest(k, score)[y].mean() for _, g in df.groupby(origin) if len(g) >= 1]
    return float(np.mean(vals))


def calibration_table(y, p, bins: int = 10) -> pd.DataFrame:
    """Reliability table over equal-count bins of predicted probability."""
    d = pd.DataFrame({"y": np.asarray(y, float), "p": np.asarray(p, float)}).sort_values("p").reset_index(drop=True)
    d["bin"] = np.minimum(np.arange(len(d)) * bins // len(d), bins - 1)
    g = d.groupby("bin").agg(n=("y", "size"), mean_predicted=("p", "mean"), observed=("y", "mean")).reset_index()
    return g


def fit_platt(margin, y):
    """Platt scaling on the given scores only (the validation split). Returns a monotone probability function."""
    m = np.asarray(margin, float).reshape(-1, 1)
    lr = LogisticRegression(C=1e6, solver="lbfgs").fit(m, np.asarray(y, int))
    a, b = float(lr.coef_[0, 0]), float(lr.intercept_[0])
    cal = lambda z: 1 / (1 + np.exp(-(a * np.asarray(z, float) + b)))  # noqa: E731
    cal.a, cal.b = a, b
    return cal


def cluster_bootstrap(df: pd.DataFrame, fn, n: int = 1000, seed: int = 42, cluster: str = "dealer_id") -> dict:
    """95% interval of fn(resample) when whole clusters (dealers) are resampled with replacement."""
    groups = df.groupby(cluster).indices                       # key -> row positions (sorted keys, as groupby iterates)
    keys = np.array(list(groups))
    pos = list(groups.values())
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(n):
        pick = rng.choice(len(keys), len(keys), replace=True)
        v = fn(df.iloc[np.concatenate([pos[k] for k in pick])].reset_index(drop=True))
        if not np.isnan(v):
            vals.append(v)
    lo, hi = (np.percentile(vals, [2.5, 97.5]) if vals else (float("nan"),) * 2)
    return {"estimate": float(fn(df)), "lo": float(lo), "hi": float(hi), "n_resamples": len(vals)}
