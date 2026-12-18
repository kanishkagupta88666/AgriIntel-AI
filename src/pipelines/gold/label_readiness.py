"""Label readiness for the nine ML tasks, computed from a Bronze build. Counts only: no model is fitted or scored.

    python -m pipelines.gold.label_readiness --data-dir DIR --out artifacts/evaluation/data_audit/label_readiness_<version>.json

For every task: entity and grain, label, horizon, origins, and per chronological split (train, validation, test) the number of
labelled rows, positives, prevalence and clusters; censoring (windows that end after the history, assigned 'unlabeled');
purged windows that cross a partition boundary; and the leakage guard. Splits use validation.leakage.assign_split, the lead's rule.
Task 9 (opportunity conversion) is an addition made possible by schema v2; tasks 7 and 8 have no supervised label.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from validation.leakage import assign_split

LOAD = {"dealer": None, "retail_sale": None, "sales_target": None, "product": None, "equipment_unit": None, "fleet_ownership": None, "customer": None,
        "parts_transaction": None, "service_record": None, "upgrade_purchase": None, "product_compatibility": None, "crm_opportunity": None,
        "crm_stage_event": None, "inventory_snapshot": ["snapshot_date", "unit_id", "dealer_id", "days_in_stock"], "inventory_movement": None,
        "crm_activity": ["customer_id", "activity_date", "outcome_status"], "dealer_cost_assumption": None}


def month_ends(start, end):
    return pd.date_range(start, end, freq="ME")


def summarise(df: pd.DataFrame, label: str, cluster: str, horizon: int, end: str) -> dict:
    df = df.assign(split=assign_split(df["as_of"], horizon, data_end=end).to_numpy())
    out = {"origins": int(df.as_of.nunique()), "rows": int(len(df))}
    for s in ("train", "validation", "test", "purged", "unlabeled", "inference"):
        x = df[df.split == s]
        if s in ("train", "validation", "test"):
            y = x[label]
            out[s] = {"rows": int(len(x)), "positives": int(y.sum()), "prevalence": round(float(y.mean()), 4) if len(x) else None,
                      "clusters": int(x[cluster].nunique()), "origins": int(x.as_of.nunique())}
        else:
            out[s] = {"rows": int(len(x))}
    return out


def customers_with_family(T, a):
    o = T["owned"]
    cur = o[(o.start_date <= a) & (o.end_date.isna() | (o.end_date > a))]
    return cur[["customer_id", "product_family"]].drop_duplicates()


def readiness(T: dict, end: str) -> dict:
    e = pd.Timestamp(end)
    R = {}
    rs = T["retail_sale"].assign(sale_date=lambda x: pd.to_datetime(x.sale_date), retail_usd=lambda x: x.retail_usd.astype(float))
    prod = T["product"][["product_id", "product_family"]]
    rs = rs.merge(T["equipment_unit"][["unit_id", "product_id"]], on="unit_id").merge(prod, on="product_id")
    own = T["fleet_ownership"].assign(start_date=lambda x: pd.to_datetime(x.start_date), end_date=lambda x: pd.to_datetime(x.end_date))
    own = own.merge(T["equipment_unit"][["unit_id", "product_id"]], on="unit_id").merge(prod, on="product_id")
    T["owned"] = own
    # 1 dealer sales risk: dealer x origin, 3 months, label = 3-month revenue below the planned target
    tg = T["sales_target"].assign(month=lambda x: pd.to_datetime(x.month), t=lambda x: x.target_retail_usd.astype(float))
    mrev = rs.assign(m=rs.sale_date.dt.to_period("M")).groupby(["dealer_id", "m"]).retail_usd.sum()
    mtg = tg.assign(m=tg.month.dt.to_period("M")).groupby(["dealer_id", "m"]).t.sum()
    rows = []
    for a in month_ends("2023-03-31", end):
        ms = pd.period_range(a.to_period("M") + 1, periods=3, freq="M")
        if ms[-1] > e.to_period("M"):
            continue
        d = T["dealer"][pd.to_datetime(T["dealer"].opened_on) <= a].dealer_id
        r = mrev.loc[mrev.index.get_level_values(1).isin(ms)].groupby(level=0).sum().reindex(d).fillna(0)
        t = mtg.loc[mtg.index.get_level_values(1).isin(ms)].groupby(level=0).sum().reindex(d)
        ok = t.notna() & (t > 0)
        rows.append(pd.DataFrame({"dealer_id": d[ok.to_numpy()].to_numpy(), "as_of": a, "y": (r[ok] < t[ok]).astype(int).to_numpy()}))
    # unlabeled / inference origins have no label by construction; include them with y=0 only to count them
    for a in month_ends("2023-03-31", end):
        if a not in {x.as_of.iloc[0] for x in rows}:
            d = T["dealer"][pd.to_datetime(T["dealer"].opened_on) <= a].dealer_id
            rows.append(pd.DataFrame({"dealer_id": d.to_numpy(), "as_of": a, "y": 0}))
    R["1_dealer_sales_risk"] = {"entity": "dealer x month-end origin", "label": "label_miss_3m: retail revenue in the next 3 months below the target planned before the origin", "horizon_months": 3,
                                **summarise(pd.concat(rows, ignore_index=True), "y", "dealer_id", 3, end)}
    # 2 equipment demand: dealer x family x target month, horizon 1, label = units retailed in that month (regression)
    u = rs.assign(m=rs.sale_date.dt.to_period("M")).groupby(["dealer_id", "product_family", "m"]).size()
    pairs = tg[["dealer_id", "product_family"]].drop_duplicates()
    ms = pd.period_range("2022-01", e.to_period("M"), freq="M")
    full = pairs.merge(pd.DataFrame({"m": ms}), how="cross")
    full["units"] = u.reindex(pd.MultiIndex.from_frame(full[["dealer_id", "product_family", "m"]])).fillna(0).to_numpy()
    full["as_of"] = full.m.dt.to_timestamp("M") - pd.offsets.MonthEnd(1)
    full = full[full.as_of >= "2023-01-31"]
    s = summarise(full.assign(y=(full.units > 0).astype(int)), "y", "dealer_id", 1, end)
    for sp in ("train", "validation", "test"):
        x = full[assign_split(full.as_of, 1, data_end=end).to_numpy() == sp]
        s[sp].update({"mean_units": round(float(x.units.mean()), 3), "zero_share": round(float((x.units == 0).mean()), 3), "series": int(x.groupby(["dealer_id", "product_family"]).ngroups)})
    R["2_equipment_demand"] = {"entity": "dealer x family x target month", "label": "units retailed in the target month (count regression; positives = months with a sale)", "horizon_months": 1, **s}
    # 3 replacement: customer x owned family x origin, 6 months
    sales_by = rs.groupby(["customer_id", "product_family"]).sale_date.apply(lambda x: np.sort(x.to_numpy()))
    rows = []
    for a in month_ends("2022-12-31", end):
        cf = customers_with_family(T, a)
        lo, hi = a, a + pd.offsets.MonthEnd(6)
        keys = pd.MultiIndex.from_frame(cf)
        hit = pd.Series([bool(len(x := sales_by.get(k, np.array([], "datetime64[ns]"))) and ((x > np.datetime64(lo)) & (x <= np.datetime64(hi))).any()) for k in keys], index=cf.index)
        rows.append(cf.assign(as_of=a, y=hit.astype(int).to_numpy()))
    rep = pd.concat(rows, ignore_index=True)
    R["3_replacement_propensity"] = {"entity": "customer x owned family x origin", "label": "label_replace_6m: new retail purchase of the same family in the next 6 months", "horizon_months": 6,
                                     **summarise(rep, "y", "customer_id", 6, end)}
    # 4 aftermarket: customers owning >= 1 unit, 3 months, any parts line
    pt = T["parts_transaction"].assign(d=lambda x: pd.to_datetime(x.transaction_date), n=lambda x: x.net_usd.astype(float))
    pt = pt[pt.n > 0].sort_values("d")
    rows = []
    for a in month_ends("2022-12-31", end):
        cf = customers_with_family(T, a).customer_id.drop_duplicates()
        w = pt[(pt.d > a) & (pt.d <= a + pd.offsets.MonthEnd(3))].customer_id.unique()
        rows.append(pd.DataFrame({"customer_id": cf.to_numpy(), "as_of": a, "y": cf.isin(w).astype(int).to_numpy()}))
    af = pd.concat(rows, ignore_index=True)
    R["4_aftermarket_propensity"] = {"entity": "customer x origin (owns a unit)", "label": "label_parts_3m: any parts line with net > 0 in the next 3 months", "horizon_months": 3,
                                     **summarise(af, "y", "customer_id", 3, end)}
    # 5 PTx: eligible (compatible, not yet bought) customer-unit x upgrade; label = purchase in next 3 months. Counted at (unit, upgrade)
    comp = T["product_compatibility"]
    up = T["upgrade_purchase"].assign(d=lambda x: pd.to_datetime(x.purchase_date))
    unk = float((comp.status == "unknown").mean())
    ptx_pos = up.groupby(up.d.dt.to_period("M")).size()
    rows = []
    for a in month_ends("2022-12-31", end):
        n_elig = len(own[(own.start_date <= a) & (own.end_date.isna() | (own.end_date > a))])
        pos = int(((up.d > a) & (up.d <= a + pd.offsets.MonthEnd(3))).sum())
        rows.append({"as_of": a, "eligible_units_upper_bound": n_elig, "purchases_next_3m": pos})
    pt5 = pd.DataFrame(rows)
    pt5["split"] = assign_split(pt5.as_of, 3, data_end=end).to_numpy()
    R["5_ptx_opportunity"] = {"entity": "owned unit x compatible upgrade x origin", "label": "upgrade purchased for the unit in the next 3 months (compatible and not already bought)", "horizon_months": 3,
                              "compatibility_unknown_share": round(unk, 4), "abstain_rule": "unknown compatibility => no score",
                              **{s: {"origins": int((pt5.split == s).sum()), "purchases": int(pt5[pt5.split == s].purchases_next_3m.sum()), "mean_eligible_unit_rows_per_origin": int(pt5[pt5.split == s].eligible_units_upper_bound.mean()) if (pt5.split == s).any() else None}
                                 for s in ("train", "validation", "test")}, "total_upgrade_purchases": int(len(up))}
    # 6 win-back: rule-based, eligible = >= 12 months since last transaction (retail, service, parts) and inactivity ratio >= 1.5
    tx = pd.concat([rs[["customer_id", "sale_date"]].rename(columns={"sale_date": "d"}), T["service_record"].assign(d=lambda x: pd.to_datetime(x.service_date))[["customer_id", "d"]],
                    pt[["customer_id", "d"]]]).sort_values("d")
    g = tx.groupby("customer_id").d.apply(lambda x: np.sort(x.to_numpy()))
    rows = []
    for a in month_ends("2022-12-31", end):
        el, yy = [], []
        for c, arr in g.items():
            past = arr[arr <= np.datetime64(a)]
            if len(past) < 2:
                continue
            gap_m = (np.datetime64(a) - past[-1]) / np.timedelta64(30, "D")
            med = np.median(np.diff(past) / np.timedelta64(30, "D"))
            if gap_m >= 12 and med > 0 and gap_m / med >= 1.5:
                el.append(c)
                yy.append(int(((arr > np.datetime64(a)) & (arr <= np.datetime64(a + pd.offsets.MonthEnd(6)))).any()))
        rows.append(pd.DataFrame({"customer_id": el, "as_of": a, "y": yy}))
    wb = pd.concat(rows, ignore_index=True)
    R["6_winback_rule"] = {"entity": "inactive customer x origin", "label": "any transaction in the next 6 months (retrospective check of a fixed rule; nothing is fitted)", "horizon_months": 6, **summarise(wb, "y", "customer_id", 6, end)}
    R["7_shap_explanations"] = {"entity": "model output", "label": "none", "status": "no label; explains the dealer-risk model and needs a trained model that this gate does not train"}
    # 8 inventory optimisation: aged units, transfers, cost assumptions
    snap = T["inventory_snapshot"]
    last = snap[pd.to_datetime(snap.snapshot_date) == pd.to_datetime(snap.snapshot_date).max()]
    mv = T["inventory_movement"]
    R["8_inventory_optimization"] = {"entity": "dealer x family x snapshot week", "label": "none (decision support evaluated by back-test of redistribution rules)", "status": "inputs available",
                                     "units_on_hand_last_snapshot": int(len(last)), "units_over_270_days_last_snapshot": int((last.days_in_stock > 270).sum()), "observed_transfers": int((mv.event_type == "transfer").sum()),
                                     "transport_cost_assumption_rows": int((T["dealer_cost_assumption"].cost_kind == "transport_per_mile").sum()),
                                     "limitation": "dealer-to-dealer distances come from synthetic county FIPS (no coordinates); no observed transfer outcome beyond the generator's own transfer rule"}
    # 9 opportunity conversion: open opportunities at origin, label = won within 3 months
    ev = T["crm_stage_event"].assign(d=lambda x: pd.to_datetime(x.event_date))
    op = T["crm_opportunity"].assign(c=lambda x: pd.to_datetime(x.created_on))
    won = ev[ev.stage == "won"].groupby("opportunity_id").d.min()
    term = ev[ev.stage.isin(["won", "lost"])].groupby("opportunity_id").d.min()
    rows = []
    for a in month_ends("2022-12-31", end):
        o = op[op.c <= a]
        t = term.reindex(o.opportunity_id)
        openm = (t.isna() | (t > a)).to_numpy()
        o = o[openm]
        w = won.reindex(o.opportunity_id)
        rows.append(pd.DataFrame({"opportunity_id": o.opportunity_id.to_numpy(), "dealer_id": o.dealer_id.to_numpy(), "as_of": a,
                                  "y": ((w > a) & (w <= a + pd.offsets.MonthEnd(3))).fillna(False).astype(int).to_numpy()}))
    cv = pd.concat(rows, ignore_index=True)
    R["9_opportunity_conversion"] = {"entity": "opportunity open at origin", "label": "won within the next 3 months", "horizon_months": 3, "added_by": "schema v2 (quoted_product_id, crm_activity, crm_close_estimate)",
                                     **summarise(cv, "y", "dealer_id", 3, end)}
    R["leakage_guards"] = {"truncation_invariance": "checked on the dealer feature builder (models.features.build_features) at 6 origins; v2 features must be added with the same check",
                           "crm_product": "use crm_opportunity.quoted_product_id, never product_id (eventual product), as a feature",
                           "close_estimates": "latest estimate with effective_date <= origin", "activity": "activity_date <= origin", "financing_offer": "effective_on <= origin; status as of the origin is not stored (status is final) - do not use as a feature",
                           "costs": "product_cost effective_date <= origin; dealer_cost_assumption effective_start <= origin", "allocation_window": "planned_on <= origin"}
    return R


def main(d: Path, out: Path):
    import duckdb  # noqa: F401  (kept out of the module header: not needed by tests that import summarise)
    T = {}
    for n, cols in LOAD.items():
        T[n] = pd.read_parquet(d / f"{n}.parquet", columns=cols)
    end = json.loads((d / "manifest.json").read_text())["history_end"]
    R = {"build_id": json.loads((d / "manifest.json").read_text())["build_id"], "data_end": end, "tasks": readiness(T, end)}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(R, indent=2, default=str))
    for k, v in R["tasks"].items():
        if isinstance(v, dict) and "train" in v and isinstance(v["train"], dict):
            print(k, {s: (v[s].get("rows"), v[s].get("positives")) for s in ("train", "validation", "test")})


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data-dir", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    main(a.data_dir, a.out)
