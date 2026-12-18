"""Is a row something a served model can be trusted on? Training-derived reference, validation-derived threshold.

Statuses, worst first: invalid_input (not a finite number), domain_violation (impossible value), missing_required (never missing
in training), unseen_category, material_ood (far outside the training envelope, beyond what validation showed),
drift (slightly outside; information only), ok. A value beyond the training minimum or maximum is not by itself a rejection.
"""
import numpy as np
import pandas as pd

from models.candidates import CONFIG

HARD = ("invalid_input", "domain_violation", "missing_required")
ORDER = (*HARD, "unseen_category", "material_ood", "drift", "ok")
SIGNED = {"yoy_3m", "gross_margin_12m", "days_to_close_estimate", "parts_net_3m", "parts_net_12m"}
UNIT_INTERVAL = {"pipe_overdue_share", "fin_share_12m", "conv_12m", "upgrade_popularity", "dealer_win_rate_12m", "has_financing_offer", "opp_demo"}
MONTHS = {"month_of_origin", "target_month"}


def _numbers(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s, errors="coerce").astype(float)


def fit_reference(train: pd.DataFrame, validation: pd.DataFrame, numeric: list, categorical: list) -> dict:
    cfg = CONFIG["applicability"]
    ref = {"numeric": {}, "categorical": {c: sorted(map(str, train[c].dropna().unique())) for c in categorical}}
    for c in numeric:
        a = _numbers(train[c])
        lo, hi = (a.quantile(q) for q in cfg["envelope"]) if a.notna().any() else (np.nan, np.nan)
        width = hi - lo if hi > lo else max(abs(hi), 1.0) if pd.notna(hi) else 1.0
        low, high = (0.0, 1.0) if c in UNIT_INTERVAL else (1.0, 12.0) if c in MONTHS else (0.0 if c not in SIGNED and a.min() >= 0 else None, None)
        ref["numeric"][c] = {"lo": None if pd.isna(lo) else float(lo), "hi": None if pd.isna(hi) else float(hi), "width": float(width),
                             "domain": [low, high], "required": bool(a.notna().all())}
    score = _extremity(validation, ref)[0]
    ref["threshold"] = float(max(np.quantile(score, cfg["quantile"]) if len(score) else 0.0, cfg["min_threshold"]))
    return ref


def _extremity(df: pd.DataFrame, ref: dict):
    """Sum over features of the distance beyond the training envelope, in envelope widths, each capped at 1."""
    parts = {}
    for c, r in ref["numeric"].items():
        if r["lo"] is None:
            continue
        x = _numbers(df[c]).to_numpy()
        with np.errstate(invalid="ignore"):
            d = np.maximum(r["lo"] - x, x - r["hi"]) / r["width"]
        parts[c] = np.clip(np.nan_to_num(d, nan=0.0, posinf=0.0, neginf=0.0), 0.0, 1.0)
    m = pd.DataFrame(parts, index=df.index)
    return m.sum(axis=1).to_numpy() if parts else np.zeros(len(df)), m


def assess(df: pd.DataFrame, ref: dict) -> pd.DataFrame:
    """One row per input row: status, extremity and the features that caused the status."""
    score, excess = _extremity(df, ref)
    flags = {s: {} for s in (*HARD, "unseen_category")}
    for c, r in ref["numeric"].items():
        raw, x = df[c], _numbers(df[c])
        flags["invalid_input"][c] = ((raw.notna() & x.isna()) | np.isinf(x)).to_numpy()
        low, high = r["domain"]
        flags["domain_violation"][c] = (((x < low - 1e-9) if low is not None else False) | ((x > high + 1e-9) if high is not None else False)) & np.ones(len(df), bool)
        flags["missing_required"][c] = (raw.isna() & r["required"]).to_numpy()
    for c, known in ref["categorical"].items():
        flags["unseen_category"][c] = (~df[c].astype(str).isin(known) & df[c].notna()).to_numpy()
    status = np.where(score > ref["threshold"], "material_ood", np.where(score > 0, "drift", "ok")).astype(object)
    reason = np.full(len(df), "", dtype=object)
    drifted = score > 0
    if drifted.any():
        names = excess.columns.to_numpy()
        for i in np.flatnonzero(drifted):
            v = excess.iloc[i].to_numpy()
            reason[i] = ", ".join(names[j] for j in np.argsort(-v)[:3] if v[j] > 0)
    for s in reversed((*HARD, "unseen_category")):
        if not flags[s]:
            continue
        m = pd.DataFrame(flags[s], index=df.index)
        hit = m.any(axis=1).to_numpy()
        status[hit] = s
        for i in np.flatnonzero(hit):
            reason[i] = ", ".join(m.columns[m.iloc[i].to_numpy()][:3])
    return pd.DataFrame({"applicability": status, "applicability_reason": reason, "extremity": score}, index=df.index)


def action(task: str, status: str) -> str:
    """none, warn, withhold or fallback."""
    if status in ("ok", "drift"):
        return "none"
    rule = CONFIG["applicability"]["actions"]["hard" if status in HARD else status]
    return rule.get(task, rule["default"])


def apply(task: str, rows: pd.DataFrame, ref: dict) -> pd.DataFrame:
    out = assess(rows, ref)
    out["action"] = [action(task, s) for s in out.applicability]
    return out
