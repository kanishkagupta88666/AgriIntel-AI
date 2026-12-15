"""Score a published model on another simulation build (a new seed) as an untouched scenario holdout.

    python -m models.holdout --models-root ROOT_A --risk-id ... --forecast-id ... --scenario-root ROOT_B

Nothing is refitted: the model, its Platt calibrator and its threshold come from ROOT_A. Only labelled rows of the
scenario build's test split (outcome windows 2026-01..2026-10) are scored, the same windows the model was tested on.
A different seed changes the customers, dealers, demand shocks and CRM draws, so this checks the model against a world
it has never seen; it is still the same simulator, so it says nothing about real-market generalisation.
"""
import argparse
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from models import data, evaluation as ev, features, revenue, risk


def run(models_root: Path, risk_id: str, forecast_id: str, scenario_root: Path) -> dict:
    card = json.loads((models_root / "models" / risk_id / "card.json").read_text())
    rk = joblib.load(models_root / "models" / risk_id / "model.joblib")
    fc = joblib.load(models_root / "models" / forecast_id / "model.joblib")
    tables, info = data.load_tables(scenario_root)
    panel = features.build_panel(tables, pd.date_range(features.FIRST_ORIGIN, info["as_of_date"], freq="ME"), info["as_of_date"])
    te = risk.labelled(panel)["test"]
    m = risk.margin(rk["kind"], rk["pre"], rk["clf"], te)
    prob = 1 / (1 + np.exp(-(rk["platt"][0] * m + rk["platt"][1])))
    y = te.label_miss_3m.astype(int).to_numpy()
    thr = card["threshold"]
    out = {"scenario_build": info["data_build_id"], "trained_on": card["data_build_id"], "rows": int(len(te)),
           "risk": {"model": rk["kind"], **ev.classification_metrics(y, prob, thr),
                    "baseline_pr_auc_prevalence": float(y.mean()),
                    "rule_trailing_attainment_pr_auc": ev.classification_metrics(
                        y, risk.baseline_scores("rule_trailing_attainment", te, 0.0), 0.0)["pr_auc"]}}
    rv = revenue.labelled(panel)["test"]
    yr = rv.label_revenue_next3m.to_numpy()
    pt = (revenue.xgb_forecast(fc["pre"], fc["model"], rv) if fc["system"] == "xgboost" else revenue.baseline_forecast("seasonal_naive", rv))
    out["forecast"] = {"system": fc["system"], "wape": ev.wape(yr, pt), "mae_usd": ev.mae(yr, pt), "bias": ev.bias(yr, pt),
                       "seasonal_naive_wape": ev.wape(yr, revenue.baseline_forecast("seasonal_naive", rv)),
                       "trailing_12m_quarter_wape": ev.wape(yr, revenue.baseline_forecast("trailing_12m_quarter", rv))}
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for a in ("--models-root", "--scenario-root"):
        ap.add_argument(a, type=Path, required=True)
    ap.add_argument("--risk-id", required=True)
    ap.add_argument("--forecast-id", required=True)
    a = ap.parse_args()
    print(json.dumps(run(a.models_root, a.risk_id, a.forecast_id, a.scenario_root), indent=2))
