"""Frozen seed-42 rankers on seeds 7 and 2026, PTx eligibility accuracy and trade feasibility on all three seeds.

    python -m models.evaluate_opportunities

Nothing is refitted. Test = 2026 outcome windows. All data is SYNTHETIC.
"""
import json

import joblib
import numpy as np
import pandas as pd

from models import candidate_run, candidates, demand, opportunities as O, operations as ops
from models.candidates import CONFIG
from models.opportunity_run import operating_frames


def frozen(task: str, saved: dict) -> dict:
    """Rebuild the scoring functions from the saved objects (no fitting)."""
    (lpre, lr), (xpre, bst), ref = saved["logistic"], saved["xgboost"], saved["stage_rate"]
    systems = {"rule": lambda d: np.asarray(O.TASKS[task]["baseline"](d, ref), float),
               "logistic": lambda d: lr.decision_function(lpre.transform(d)),
               "xgboost": lambda d: bst.predict(xpre.transform(d), output_margin=True)}
    a, b = saved["platt"]
    return {"systems": systems, "score": systems[saved["chosen"]], "calibrate": lambda m: 1 / (1 + np.exp(-(a * m + b)))}


def eligibility(t: dict, a) -> dict:
    """PTx: every scored pair must be 'compatible' and not already bought; every later purchase should have been eligible."""
    a = pd.Timestamp(a)
    rows = O.C.ptx_rows(t, a)
    comp = t["product_compatibility"].set_index(["base_product_id", "upgrade_product_id"]).status
    base = t["equipment_unit"].set_index("unit_id").product_id
    pairs = pd.MultiIndex.from_arrays([rows.unit_id.map(base), rows.upgrade_product_id])
    up = t["upgrade_purchase"]
    bought = pd.MultiIndex.from_frame(up[up.purchase_date <= a][["unit_id", "upgrade_product_id"]])
    mine = pd.MultiIndex.from_frame(rows[["unit_id", "upgrade_product_id"]])
    later = up[(up.purchase_date > a) & (up.purchase_date <= a + pd.offsets.MonthEnd(3)) & up.unit_id.isin(rows.unit_id)]
    return {"as_of": str(a.date()), "scored_pairs": int(len(rows)), "not_compatible": int((comp.reindex(pairs).to_numpy() != "compatible").sum()),
            "already_bought": int(mine.isin(bought).sum()),
            "later_purchases_on_scored_units": int(len(later)),
            "later_purchases_that_were_eligible": int(pd.MultiIndex.from_frame(later[["unit_id", "upgrade_product_id"]]).isin(mine).sum())}


def main():
    root = candidate_run.preview_root()
    active = json.loads((root / "gold" / "active.json").read_text())
    saved = joblib.load(root / "models" / active["opportunity_bundle_id"] / "models.joblib")
    dm = joblib.load(root / "models" / active["demand_model_id"] / "model.joblib")
    out = {"bundle": active["opportunity_bundle_id"], "seeds": {}}
    for r in [CONFIG["primary"], *CONFIG["robustness"]]:
        t, i = candidates.load(r["build_id"])
        res = {"build_id": r["build_id"]}
        if r["seed"] != CONFIG["primary"]["seed"]:
            for task in O.TASKS:
                p = O.panel(task, t, i["as_of_date"])
                f = frozen(task, saved[task])
                e = O.evaluate(task, f, p[(p.split == "test") & p.y.notna()])
                chosen = saved[task]["chosen"]
                res[task] = {"prevalence": e["prevalence"], "chosen": chosen, "brier": e["brier"], **{f"{k}_{n}": e["systems"][n][k]
                             for n in dict.fromkeys([chosen, "rule"]) for k in ("pr_auc", "precision_at_k", "lift_at_k")}}
            res["winback"] = O.evaluate_winback(t, i["as_of_date"])
        dp = demand.panel(t, i["as_of_date"])
        dp = dp[dp.split == "inference"]
        preds = dp.assign(forecast_units=demand.predict(dm, dp))
        fr = operating_frames(t, i["as_of_date"], preds)
        trades = ops.trade_candidates(fr["stock"], fr["need"], fr["brands"], fr["value"], CONFIG["assumptions"]["trade"], fr["mile"])
        res["trades"] = ops.check_trades(trades, fr["stock"], fr["need"], fr["brands"])
        res["ptx_eligibility"] = eligibility(t, "2026-06-30")
        out["seeds"][str(r["seed"])] = res
    out["peak_rss_mb"] = candidate_run.peak_mb()
    (candidate_run.REPORTS / "opportunity_robustness.json").write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
