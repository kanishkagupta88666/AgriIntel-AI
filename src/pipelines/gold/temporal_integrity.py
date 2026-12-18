"""Temporal integrity of a generator 2.0 build: as-of visibility of every event table, CRM chronology and event history.

    python -m pipelines.gold.temporal_integrity --data-dir DIR --root SCRATCH_GOLD_ROOT --out FILE

1. every table is classified for truncation (validation.leakage.check_tables_classified);
2. truncating all 26 tables at each origin leaves no row dated after the origin, and a later origin's view contains the earlier one's;
3. event-history rules for the v2 tables (close-estimate revisions, activities, offers, orders, launches);
4. the dealer feature builder gives identical features from truncated tables (lead's truncation-invariance check);
5. panel labels exist only for complete windows and every target in a window was planned before the origin.
No model is trained or scored.
"""
import argparse
import json
from pathlib import Path

import pandas as pd

from models import data as mdata
from models import features as F
from validation import leakage as L
from validation.run import load_tables

ORIGINS = ["2023-03-31", "2023-12-31", "2024-06-30", "2025-02-28", "2025-11-30", "2026-07-31"]
DATE_COLS = {"crm_activity": "activity_date", "crm_close_estimate": "effective_date", "financing_offer": "effective_on", "product_cost": "effective_date",
             "allocation_window": "planned_on", "dealer_order": "order_date", "retail_sale": "sale_date", "crm_stage_event": "event_date", "crm_opportunity": "created_on"}


def dt(s):
    return pd.to_datetime(s)


def event_rules(T: dict) -> dict:
    op, ev, ce, act = T["crm_opportunity"], T["crm_stage_event"], T["crm_close_estimate"], T["crm_activity"]
    fo, rs, do, aw, pr, eu, ws = T["financing_offer"], T["retail_sale"], T["dealer_order"], T["allocation_window"], T["product"], T["equipment_unit"], T["wholesale_shipment"]
    first = ev.sort_values(["opportunity_id", "sequence"]).groupby("opportunity_id").event_date.first()
    term = ev[ev.stage.isin(["won", "lost"])].groupby("opportunity_id").event_date.min()
    last = ev.groupby("opportunity_id").event_date.max()
    o = op.set_index("opportunity_id")
    r = {}
    r["opportunity_first_event_on_creation_day"] = int((dt(first.reindex(o.index).dropna()) != dt(o.created_on.reindex(first.dropna().index))).sum())
    r["stage_events_strictly_increasing_sequence"] = int((ev.sort_values(["opportunity_id", "sequence"]).groupby("opportunity_id").event_date.apply(lambda x: (dt(x).diff().dropna() < pd.Timedelta(0)).any())).sum())
    c = ce.assign(t=dt(ce.opportunity_id.map(term)), c=dt(ce.opportunity_id.map(o.created_on)), e=dt(ce.effective_date))
    r["close_estimate_before_creation"] = int((c.e < c.c).sum())
    r["close_estimate_on_or_after_close"] = int((c.t.notna() & (c.e >= c.t)).sum())
    r["close_estimate_expected_before_effective"] = int((dt(ce.expected_close_on).notna() & (dt(ce.expected_close_on) < c.e)).sum())
    a = act[act.opportunity_id.notna()].assign(d=lambda x: dt(x.activity_date), c=lambda x: dt(x.opportunity_id.map(o.created_on)), l=lambda x: dt(x.opportunity_id.map(last)))
    r["activity_before_opportunity_creation"] = int((a.d < a.c).sum())
    r["activity_after_last_known_stage_event"] = int((a.l.notna() & (a.d > a.l)).sum())
    f = rs[rs.finance_flag].merge(fo, left_on="finance_offer_id", right_on="offer_id")
    r["financed_sale_before_offer"] = int((dt(f.sale_date) < dt(f.effective_on)).sum())
    r["accepted_offer_on_unwon_opportunity"] = int((fo.status.eq("accepted") & fo.opportunity_id.notna() & ~fo.opportunity_id.isin(ev[ev.stage == "won"].opportunity_id)).sum())
    r["offer_before_opportunity_creation"] = int((fo.opportunity_id.notna() & (dt(fo.effective_on) < dt(fo.opportunity_id.map(o.created_on)))).sum())
    r["unaccepted_offer_on_won_opportunity"] = int((fo.status.ne("accepted") & fo.opportunity_id.isin(ev[ev.stage == "won"].opportunity_id)).sum())
    r["order_filled_before_ordered"] = int((do.filled_on.notna() & (dt(do.filled_on) < dt(do.order_date))).sum())
    r["allocation_planned_after_window_start"] = int((dt(aw.planned_on) > dt(aw.window_start)).sum())
    lp = dt(pr.set_index("product_id").launched_on)
    r["shipment_before_product_launch"] = int((dt(ws.shipped_on) < ws.unit_id.map(eu.set_index("unit_id").product_id).map(lp)).sum())
    r["opportunity_quote_before_launch"] = int((dt(op.created_on) < op.quoted_product_id.map(lp)).sum())
    r["won_product_differs_from_quote_but_unwon_does"] = int(((op.product_id != op.quoted_product_id) & ~op.opportunity_id.isin(ev[ev.stage == "won"].opportunity_id)).sum())
    pc = T["product_cost"]
    r["product_cost_effective_before_launch"] = int((dt(pc.effective_date) < pc.product_id.map(lp).clip(lower=pd.Timestamp("2022-01-01"))).sum())
    return r


def main(d: Path, root: Path, out: Path):
    T = load_tables(d)
    end = json.loads((d / "manifest.json").read_text())["history_end"]
    res = {"build_id": json.loads((d / "manifest.json").read_text())["build_id"], "origins": ORIGINS}
    res["tables_classified"] = L.check_tables_classified(list(T)).__dict__
    vis, nested, prev = {}, [], None
    for a in ORIGINS:
        tr = L.truncate(T, a, data_end=end)
        late = {n: int((dt(tr[n][c]) > pd.Timestamp(a)).sum()) for n, c in DATE_COLS.items() if n in tr}
        vis[a] = {"rows_after_origin": late, "v2_rows_visible": {n: int(len(tr[n])) for n in ("crm_activity", "crm_close_estimate", "financing_offer", "product_cost", "allocation_window", "dealer_order")}}
        if prev is not None:
            nested.append(all(len(prev[n]) <= len(tr[n]) for n in tr))
        prev = tr
    res["truncation_visibility"] = vis
    res["truncation_nested"] = all(nested)
    res["rows_visible_after_origin_total"] = sum(sum(v["rows_after_origin"].values()) for v in vis.values())
    res["event_history_violations"] = event_rules(T)
    tb, info = mdata.load_tables(root)
    res["feature_truncation_invariance"] = L.check_truncation_invariance(F.build_features, tb, ORIGINS, ["dealer_id"]).__dict__
    origins = pd.date_range("2023-03-31", end, freq="ME")
    panel = F.build_panel(tb, origins, end)
    res["panel"] = {"rows": int(len(panel)), "splits": panel.split.value_counts().to_dict()}
    res["label_window_checks"] = [c.__dict__ for c in L.check_label_windows(panel, 3, "label_miss_3m", data_end=end)]
    res["targets_known_at_origin"] = L.check_targets_known_at_origin(panel, tb["sales_target"]).__dict__
    res["all_pass"] = (res["rows_visible_after_origin_total"] == 0 and res["truncation_nested"] and all(v == 0 for v in res["event_history_violations"].values())
                       and res["feature_truncation_invariance"]["status"] == "pass" and res["targets_known_at_origin"]["status"] == "pass" and all(c["status"] == "pass" for c in res["label_window_checks"]))
    out.write_text(json.dumps(res, indent=2, default=str))
    print(json.dumps({k: res[k] for k in ("rows_visible_after_origin_total", "truncation_nested", "event_history_violations", "all_pass")}, indent=1, default=str))
    print("feature invariance", res["feature_truncation_invariance"]["status"], "targets", res["targets_known_at_origin"]["status"], "labels", [c["status"] for c in res["label_window_checks"]])


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data-dir", type=Path, required=True)
    ap.add_argument("--root", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    main(a.data_dir, a.root, a.out)
