"""S7 investigation: the revenue rule vs the lead-count rule on labelled injected scenarios.

    python -m models.evaluate_anomalies --scenarios DIR   (DIR holds s42.json, s7.json, s2026.json and their builds)

Seed 42 holds the original S7 injections (the signal was chosen by looking at them). Seeds 7 and 2026 are held out:
different dealers and months, never used to choose the signal or the threshold. All data is SYNTHETIC.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from models import candidate_run, candidates, operations as ops
from models.candidates import CONFIG


def revenue_rule(rs: pd.DataFrame) -> list[tuple]:
    """The first S7 rule: dealer-month revenue against its own rolling 12-month median/std, |z| > 3.5."""
    dm = rs.assign(ym=rs.sale_date.dt.to_period("M")).groupby(["dealer_id", "ym"]).retail_usd.sum().unstack(fill_value=0)
    roll = dm.T.rolling(12, min_periods=6)
    z = ((dm.T - roll.median().shift(1)) / roll.std().shift(1)).T
    return [(dm.index[a], dm.columns[b]) for a, b in zip(*np.where(np.abs(z.values) > ops.ANOMALY_Z))]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--scenarios", type=Path, required=True)
    w = ap.parse_args(argv).scenarios
    out = {"threshold": ops.ANOMALY_Z, "match_window_months_before": [1, 3], "labelled_scenarios": {}, "approved_candidate_alert_volume": {}}
    for seed in (42, 7, 2026):
        meta = json.loads((w / f"s{seed}.json").read_text())
        d = Path(meta["dir"])
        op = pd.read_parquet(d / "crm_opportunity.parquet", columns=["dealer_id", "created_on"]).assign(created_on=lambda x: pd.to_datetime(x.created_on))
        rs = pd.read_parquet(d / "retail_sale.parquet", columns=["dealer_id", "sale_date", "retail_usd"])
        rs = rs.assign(sale_date=pd.to_datetime(rs.sale_date), retail_usd=rs.retail_usd.astype(float))
        ids = pd.read_parquet(d / "dealer.parquet").dealer_id.tolist()
        truth = [(ids[i], pd.Period(m, "M")) for i, m, _ in meta["injections"]]
        f = ops.lead_anomalies(op, rs.sale_date.max() + pd.offsets.MonthEnd(0))
        flags = list(zip(f.dealer_id, f.month))
        old = revenue_rule(rs)
        months = int(f.month.max().ordinal - pd.Period("2023-01", "M").ordinal) + 1
        out["labelled_scenarios"][str(seed)] = {
            "role": "design (original S7)" if seed == 42 else "held out",
            "lead_rule": ops.score_anomalies(flags, truth, months),
            "revenue_rule_same_month": ops.score_anomalies(old, truth, months, early=0, late=0),
            "revenue_rule_any_of_next_months": ops.score_anomalies(old, truth, months, early=0, late=-2)}
    for r in [CONFIG["primary"], *CONFIG["robustness"]]:
        t, i = candidates.load(r["build_id"])
        f = ops.lead_anomalies(t["crm_opportunity"], i["as_of_date"])
        months = f.month.nunique()
        out["approved_candidate_alert_volume"][str(r["seed"])] = {"flags": int(len(f)), "per_month": round(len(f) / 46, 2), "spikes": int((f.direction == "spike").sum()), "months_with_flags": int(months)}
    candidate_run.REPORTS.mkdir(parents=True, exist_ok=True)
    (candidate_run.REPORTS / "anomaly_evaluation.json").write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
