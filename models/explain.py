"""Additive attributions for the risk model (docs/ml/ML_METHODOLOGY.md section 8). SYNTHETIC data; not causal.

Both explainers return values that add up to the raw log-odds margin: base + sum(values) = margin, within 1e-4.
XGBoost: shap.TreeExplainer, interventional, background = 200 training rows (seed 42).
Logistic: exact linear attributions coef * (x - background mean) on the transformed design.
The calibrator is monotone, so attributions explain the ranking margin, not the calibrated probability.
"""
import numpy as np
import pandas as pd
import shap

SEED = 42
TOLERANCE = 1e-4


def base_feature(design_name: str) -> str:
    """'num__rev_3m' and 'num__missingindicator_rev_3m' -> 'rev_3m'; 'cat__size_band_small' -> 'size_band'."""
    prefix, _, rest = design_name.partition("__")
    if prefix == "cat":
        for c in ("territory_id", "size_band"):
            if rest.startswith(c):
                return c
    return rest.replace("missingindicator_", "")


def design_names(pre) -> list[str]:
    return list(pre.get_feature_names_out())


def background(train: pd.DataFrame, n: int = 200) -> pd.DataFrame:
    return train.sample(min(n, len(train)), random_state=SEED)


def attributions(kind: str, pre, clf, df: pd.DataFrame, train: pd.DataFrame) -> dict:
    """values (rows x design columns), base (scalar), margin (rows), names."""
    X, Xb = pre.transform(df), pre.transform(background(train))
    names = design_names(pre)
    if kind == "logistic":
        coef = clf.coef_[0]
        mu = Xb.mean(axis=0)
        values = (X - mu) * coef
        base = float(clf.intercept_[0] + (mu * coef).sum())
        margin = clf.decision_function(X)
    else:
        exp = shap.TreeExplainer(clf, data=Xb, feature_perturbation="interventional")
        e = exp(X)
        values, base = e.values, float(np.mean(e.base_values))
        margin = clf.predict(X, output_margin=True)
    return {"values": np.asarray(values, float), "base": base, "margin": np.asarray(margin, float), "names": names}


def additivity_error(a: dict) -> float:
    return float(np.max(np.abs(a["base"] + a["values"].sum(axis=1) - a["margin"])))


def by_feature(a: dict) -> pd.DataFrame:
    """Sum design columns that belong to one original feature (one-hots, missing indicators): still additive."""
    cols = pd.Series([base_feature(n) for n in a["names"]])
    out = pd.DataFrame(a["values"]).T.groupby(cols.to_numpy(), sort=False).sum().T
    return out
