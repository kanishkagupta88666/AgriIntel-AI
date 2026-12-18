"""Classification and ranking metrics. PR-AUC here is sklearn `average_precision_score` (step-wise, not trapezoidal)."""
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, log_loss, precision_recall_curve, roc_auc_score, roc_curve


def threshold_metrics(y, p, t) -> dict:
    f = np.asarray(p) >= t
    y = np.asarray(y).astype(bool)
    tp, fp, fn, tn = int((f & y).sum()), int((f & ~y).sum()), int((~f & y).sum()), int((~f & ~y).sum())
    pr, rc = tp / max(tp + fp, 1), tp / max(tp + fn, 1)
    spec = tn / max(tn + fp, 1)
    fb = lambda b: 0.0 if pr + rc == 0 else (1 + b * b) * pr * rc / (b * b * pr + rc)  # noqa: E731
    return {"threshold": float(t), "tp": tp, "fp": fp, "fn": fn, "tn": tn, "accuracy": (tp + tn) / max(len(y), 1), "balanced_accuracy": (rc + spec) / 2,
            "precision": pr, "recall": rc, "f1": fb(1), "f2": fb(2), "specificity": spec, "fpr": 1 - spec, "fnr": 1 - rc, "flagged_share": (tp + fp) / max(len(y), 1)}


def ece(y, p, bins: int = 10) -> float:
    """Expected calibration error over equal-count bins."""
    order = np.argsort(p, kind="stable")
    return float(sum(len(i) * abs(np.mean(np.asarray(y)[i]) - np.mean(np.asarray(p)[i])) for i in np.array_split(order, bins) if len(i)) / len(p))


def reliability(y, p, bins: int = 10) -> list:
    order = np.argsort(p, kind="stable")
    return [{"mean_predicted": float(np.asarray(p)[i].mean()), "observed": float(np.asarray(y)[i].mean()), "n": int(len(i))} for i in np.array_split(order, bins) if len(i)]


def ranking(df: pd.DataFrame, ks, value: str | None = None) -> dict:
    """Mean over origins of precision, recall, lift, NDCG, MAP (and value captured) in the top k by `s`."""
    out = {}
    for k in ks:
        rows = []
        for _, g in df.groupby("as_of"):
            g = g.sort_values("s", ascending=False, kind="stable")
            y, pos = g.y.to_numpy(float), g.y.sum()
            top = y[:k]
            disc = 1 / np.log2(np.arange(2, len(top) + 2))
            ideal = disc[: int(min(pos, len(top)))].sum()
            ap = (np.cumsum(top) / np.arange(1, len(top) + 1) * top).sum() / max(min(pos, k), 1)
            r = {"precision": top.mean(), "recall": top.sum() / pos if pos else np.nan, "lift": top.mean() / y.mean() if pos else np.nan,
                 "ndcg": (top * disc).sum() / ideal if ideal else np.nan, "map": ap if pos else np.nan}
            if value:
                v = g[value].fillna(0).to_numpy(float)
                best = np.sort(v)[::-1][:k].sum()
                r["value_captured"] = v[:k].sum() / best if best else np.nan
            rows.append(r)
        out[str(k)] = {m: float(np.nanmean([r[m] for r in rows])) for m in rows[0]}
    return out


def gains(y, s, points: int = 20) -> list:
    order = np.argsort(-np.asarray(s), kind="stable")
    cum = np.cumsum(np.asarray(y)[order]) / max(np.sum(y), 1)
    return [{"share_contacted": (i + 1) / points, "share_of_positives": float(cum[int(len(cum) * (i + 1) / points) - 1])} for i in range(points)]


def curves(y, s, n: int = 100) -> dict:
    fpr, tpr, _ = roc_curve(y, s)
    pr, rc, _ = precision_recall_curve(y, s)
    pick = lambda a: a[np.unique(np.linspace(0, len(a) - 1, n).astype(int))].round(5).tolist()  # noqa: E731
    return {"roc": {"fpr": pick(fpr), "tpr": pick(tpr)}, "pr": {"recall": pick(rc), "precision": pick(pr)}}


def scores_only(y, s) -> dict:
    return {"pr_auc": float(average_precision_score(y, s)), "roc_auc": float(roc_auc_score(y, s))}


def probability_metrics(y, p) -> dict:
    p = np.clip(np.asarray(p, float), 1e-7, 1 - 1e-7)
    return {"brier": float(np.mean((p - y) ** 2)), "log_loss": float(log_loss(y, p, labels=[0, 1])), "ece": ece(y, p)}
