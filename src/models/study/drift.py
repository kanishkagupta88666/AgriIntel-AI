"""Feature drift and out-of-range share, train against test, per classification task.

    python -m models.study.drift
"""
import json

import numpy as np
import pandas as pd

from models import candidate_run, data
from models.study.tasks import TASK_NAMES, spec


def psi(a: pd.Series, b: pd.Series) -> float:
    """Population stability index on training deciles; missing is its own bin."""
    edges = np.unique(a.dropna().quantile(np.linspace(0, 1, 11)).to_numpy())
    cut = (lambda s: np.searchsorted(edges[1:-1], s, side="right")) if len(edges) > 1 else (lambda s: np.zeros(len(s), int))
    share = []
    for s in (a, b):
        codes = np.where(s.isna(), -1, cut(s.fillna(0)))
        share.append(pd.Series(codes).value_counts(normalize=True))
    p, q = share[0].align(share[1], fill_value=0)
    p, q = p.clip(lower=1e-4), q.clip(lower=1e-4)
    return float(((q - p) * np.log(q / p)).sum())


def main():
    t, info = data.load_tables(candidate_run.preview_root())
    out = {}
    for task in TASK_NAMES:
        s = spec(task)
        p = s["panel"](t, info["as_of_date"])
        tr, te = p[p.split == "train"], p[p.split == "test"]
        rows = []
        for c in s["numeric"]:
            a, b = tr[c].astype(float), te[c].astype(float)
            outside = float(((b < a.min()) | (b > a.max())).mean())
            rows.append({"feature": c, "psi": psi(a, b), "test_share_outside_train_range": outside})
        unseen = {c: float((~te[c].isin(set(tr[c]))).mean()) for c in s["categorical"]}
        out[task] = {"features": sorted(rows, key=lambda r: -r["psi"]), "unseen_category_share": unseen,
                     "rows_with_any_value_outside_train_range": float(pd.concat([(te[c].astype(float) < tr[c].min()) | (te[c].astype(float) > tr[c].max()) for c in s["numeric"]], axis=1).any(axis=1).mean())}
        print(task, "max PSI", round(out[task]["features"][0]["psi"], 2), out[task]["features"][0]["feature"], "rows outside range", round(out[task]["rows_with_any_value_outside_train_range"], 3))
    (candidate_run.REPORTS / "drift.json").write_text(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
