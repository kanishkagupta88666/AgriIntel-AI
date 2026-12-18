"""CRM lifecycle profile (A1-DQ11 acceptance): from actual tables, no hand-entered values.

    python -m pipelines.gold.profile_crm --data-dir BRONZE_DIR [--data-dir ...] --out artifacts/evaluation/data_audit/crm_profile.json

Reports per build: final-stage mix, days from opportunity creation to won / lost, share of opportunities open more
than 180 days at history end, and, at each quarter-end origin, the share of the next quarter's retail sales that
were already linked to an opportunity open at the origin (the leak the 1a.2 generator had), plus the share of
open-at-origin opportunities that are later won. Everything uses only rows dated on or before the origin to define "open".
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd


def crm_metrics(opp: pd.DataFrame, ev: pd.DataFrame, rs: pd.DataFrame) -> dict:
    ev = ev.assign(event_date=pd.to_datetime(ev.event_date)).sort_values(["opportunity_id", "sequence"])
    opp = opp.assign(created_on=pd.to_datetime(opp.created_on))
    end = ev.event_date.max()
    last = ev.groupby("opportunity_id").tail(1).set_index("opportunity_id")
    final = last.stage
    closed = last[last.stage.isin(["won", "lost"])].join(opp.set_index("opportunity_id").created_on)
    closed = closed.assign(days=(closed.event_date - closed.created_on).dt.days)
    q = lambda s: {k: float(v) for k, v in s.quantile([0.05, 0.5, 0.95]).round(1).items()}
    open_now = opp[~opp.opportunity_id.isin(closed.index)]
    over180 = float(((end - open_now.created_on).dt.days > 180).mean()) if len(open_now) else float("nan")
    rs = rs.assign(sale_date=pd.to_datetime(rs.sale_date))
    out = {"opportunities": int(len(opp)), "final_stage_share": {k: round(float(v), 4) for k, v in final.value_counts(normalize=True).items()},
           "days_to_won": q(closed[closed.stage == "won"].days), "days_to_lost": q(closed[closed.stage == "lost"].days),
           "share_open_over_180_days_at_end": over180, "origins": []}
    start = opp.created_on.min() + pd.Timedelta(days=200)
    for o in pd.date_range(start.normalize(), end - pd.Timedelta(days=95), freq="QE"):
        horizon = o + pd.DateOffset(months=3)
        seen = ev[ev.event_date <= o].groupby("opportunity_id").tail(1)
        open_ids = set(seen[~seen.stage.isin(["won", "lost"])].opportunity_id)
        nxt = rs[(rs.sale_date > o) & (rs.sale_date <= horizon)]
        won_later = [i for i in open_ids if final.get(i) == "won" and last.event_date.get(i) <= horizon]
        out["origins"].append({"origin": str(o.date()), "open_opportunities": len(open_ids), "next_quarter_sales": int(len(nxt)),
                               "share_of_next_quarter_sales_in_open_pipeline": float(nxt.opportunity_id.isin(open_ids).mean()) if len(nxt) else float("nan"),
                               "share_of_open_won_within_quarter": len(won_later) / len(open_ids) if open_ids else float("nan")})
    o = pd.DataFrame(out["origins"])
    out["mean_share_of_next_quarter_sales_in_open_pipeline"] = float(o.share_of_next_quarter_sales_in_open_pipeline.mean())
    out["mean_share_of_open_won_within_quarter"] = float(o.share_of_open_won_within_quarter.mean())
    return out


def load(d: Path) -> tuple:
    return tuple(pd.read_parquet(d / f"{t}.parquet") for t in ("crm_opportunity", "crm_stage_event", "retail_sale"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data-dir", type=Path, action="append", required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    res = {}
    for d in a.data_dir:
        m = json.loads((d / "manifest.json").read_text())["build_id"]
        res[m] = crm_metrics(*load(d))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(res, indent=2))
    for k, v in res.items():
        print(k, {x: v[x] for x in ("final_stage_share", "days_to_won", "days_to_lost", "share_open_over_180_days_at_end",
                                    "mean_share_of_next_quarter_sales_in_open_pipeline", "mean_share_of_open_won_within_quarter")})
