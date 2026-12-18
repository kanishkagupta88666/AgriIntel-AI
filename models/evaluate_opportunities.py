"""Frozen seed-42 rankers on seeds 7 and 2026, PTx eligibility accuracy and trade feasibility on all three seeds.

    python -m models.evaluate_opportunities

Nothing is refitted. Test = 2026 outcome windows. All data is SYNTHETIC.
"""
import json

import joblib
import numpy as np
import pandas as pd

from sklearn.metrics import average_precision_score

from models import candidate_run, candidates, demand, opportunities as O, operations as ops
from models.study import metrics as M
from models.study.tasks import spec
from models.candidates import CONFIG
from models.opportunity_run import operating_frames


def frozen(task: str, saved: dict, t: dict, a) -> tuple[dict, pd.DataFrame]:
    """The served champion's scoring function on another seed's panel; nothing is fitted there (rules use that panel's own inputs)."""
    s = spec(task)
    p = s["panel"](t, a)
    tr, te = p[(p.split == "train") & p.y.notna()], p[(p.split == "test") & p.y.notna()].reset_index(drop=True)
    model = saved["model"]
    score = model.score(te) if model else np.asarray(s["rules"][saved["champion"]](te, tr), float)
    rule_name = "rule: cycle-adjusted (least overdue first)" if task == "winback" else next(iter(s["rules"]))
    out = {"champion": saved["champion"], "prevalence": float(te.y.mean())}
    for label, sc in (("champion", score), ("rule", np.asarray(s["rules"][rule_name](te, tr), float))):
        k = str(s["k"])
        rank = M.ranking(pd.DataFrame({"as_of": te.as_of, "y": te.y, "s": sc}), [s["k"]])[k]
        out |= {f"pr_auc_{label}": float(average_precision_score(te.y, sc)), f"precision_at_k_{label}": rank["precision"], f"lift_at_k_{label}": rank["lift"]}
    return out, te


def segments(task: str, te: pd.DataFrame, saved: dict, t: dict, a) -> list:
    """Served method by farm size and fleet size (test rows, previously inspected)."""
    s, out = spec(task), []
    model = saved["model"]
    score = model.score(te) if model else np.asarray(s["rules"][saved["champion"]](te, None), float)
    bands = {"farm_size": pd.qcut(te.acres.rank(method="first"), 3, labels=["small farm", "mid farm", "large farm"]),
             "fleet_size": pd.cut(te.units_owned, [-1, 2, 6, 1e9], labels=["0-2 units", "3-6 units", "7+ units"])}
    for name, b in bands.items():
        for v, i in te.groupby(b, observed=True).indices.items():
            y = te.y.to_numpy()[i]
            row = {"segment": name, "value": str(v), "n": int(len(i)), "positives": int(y.sum()), "prevalence": float(y.mean())}
            if 0 < y.sum() < len(y):
                row |= M.scores_only(y, score[i])
            out.append(row)
    return out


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
            for task in [*O.TASKS, "winback"]:
                res[task], _ = frozen(task, saved[task], t, i["as_of_date"])
        else:
            subgroups = {task: segments(task, frozen(task, saved[task], t, i["as_of_date"])[1], saved[task], t, i["as_of_date"]) for task in ("aftermarket", "replacement", "ptx", "winback")}
            (candidate_run.REPORTS / "subgroups.json").write_text(json.dumps(subgroups, indent=2))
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
