"""One description per classification task: panel, features, feature groups, rule baselines, capacity and grouping."""
import numpy as np
import pandas as pd

from models import features, opportunities as O
from pipelines.features import customer as C
from pipelines.features.dealer import V2_COLUMNS
from validation.leakage import assign_split


def _rand(d):
    return ((pd.util.hash_pandas_object(d[["customer_id", "as_of"]], index=False) % 10**9) / 1e9).to_numpy()


def winback_panel(t: dict, data_end) -> pd.DataFrame:
    tx = pd.concat([t["retail_sale"][["customer_id", "sale_date"]].rename(columns={"sale_date": "d"}),
                    t["service_record"][["customer_id", "service_date"]].rename(columns={"service_date": "d"}),
                    t["parts_transaction"][["customer_id", "transaction_date"]].rename(columns={"transaction_date": "d"})]).drop_duplicates()
    out, end = [], pd.Timestamp(data_end)
    for a in O.origins(data_end):
        r = O.winback(t, a)
        if r.empty:
            continue
        cf = C.customer_frame(t, a, C.owned_units(t, a))
        past = tx[tx.d <= a]
        r = r.join(cf, on="customer_id", how="inner")
        r["visits"] = r.customer_id.map(past.groupby("customer_id").size())
        r["visits_per_year"] = r.visits / r.tenure_years.clip(lower=0.5)
        r["median_gap_days"] = r.months_inactive * 30.44 / r.inactivity_ratio
        done = a + pd.offsets.MonthEnd(6) <= end
        r["y"] = r.customer_id.isin(tx.customer_id[(tx.d > a) & (tx.d <= a + pd.offsets.MonthEnd(6))]).astype(float) if done else np.nan
        r["split"] = assign_split(pd.Series([a]), 6, data_end=data_end).iloc[0]
        out.append(r)
    return pd.concat(out, ignore_index=True)


def risk_panel(t: dict, data_end) -> pd.DataFrame:
    p = features.build_panel(t, pd.date_range(features.FIRST_ORIGIN, data_end, freq="ME"), data_end)
    return p.rename(columns={"label_miss_3m": "y"})


R = V2_COLUMNS
RISK_GROUPS = {
    "F0 sales and season": ["rev_1m", "rev_3m", "rev_6m", "rev_12m", "units_3m", "units_12m", "rev_3m_last_year", "yoy_3m", "rev_next3_last_year", "month_of_origin",
                            "attain_3m", "attain_6m", "attain_12m", "target_next3m", "seasonal_naive_attainment", "target_next3m_over_rev12"],
    "F1 dealer": ["capacity_units", "tenure_years", "brand_count", "territory_id", "size_band"],
    "F2 inventory and allocation": ["stock_units", "aged_180", "aged_365", "floorplan_60d", "mos_proxy", "alloc_next3m_units", "alloc_over_units_3m", "unfilled_order_units_180d"],
    "F3 CRM pipeline": ["pipe_lead", "pipe_quote", "pipe_negotiation", "pipe_value_usd", "conv_12m", "pipe_due_value_usd", "pipe_due_count", "pipe_overdue_share"],
    "F4 engagement and aftermarket": ["activity_90d", "demo_90d", "service_labor_3m", "service_labor_12m", "parts_net_3m", "parts_net_12m"],
    "F5 financing and margin": ["fin_offers_90d", "fin_offer_rate_90d", "fin_share_12m", "gross_margin_12m"]}
CUSTOMER_GROUPS = {"F0 purchase history": ["days_since_purchase", "upgrades_bought"], "F1 customer profile": ["acres", "tenure_years", "crop_segment", "state", "units_owned"],
                   "F3 CRM pipeline": ["open_opps"], "F4 engagement and aftermarket": ["service_12m", "labor_12m", "parts_net_12m", "parts_lines_12m", "days_since_parts", "activity_90d"]}
ORDER = ["pr_auc"]


def spec(name: str) -> dict:
    if name == "risk":
        return {"panel": risk_panel, "numeric": features.NUMERIC, "categorical": features.CATEGORICAL, "cluster": "dealer_id", "horizon": 3, "ks": [3, 10, 20], "k": 10,
                "groups": RISK_GROUPS, "segments": ["size_band", "territory_id"], "value": "label_realized_shortfall_usd",
                "rules": {"rule: seasonal-naive attainment": lambda d, tr: (1 - d.seasonal_naive_attainment).fillna(0).to_numpy(),
                          "rule: trailing attainment": lambda d, tr: (1 - d.attain_3m).fillna(0).to_numpy()}}
    if name == "winback":
        return {"panel": winback_panel, "cluster": "customer_id", "horizon": 6, "ks": [20, 100, 200], "k": 100, "value": None, "segments": ["crop_segment"],
                "numeric": ["months_inactive", "inactivity_ratio", "value_36m_usd", "median_gap_days", "visits", "visits_per_year"] + C.CUSTOMER,
                "categorical": ["crop_segment", "state"],
                "groups": {"F0 inactivity and value": ["months_inactive", "inactivity_ratio", "value_36m_usd", "median_gap_days", "visits", "visits_per_year"], **CUSTOMER_GROUPS},
                "rules": {"random": lambda d, tr: _rand(d), "rule: spec score (silence x value)": lambda d, tr: d.score.to_numpy(),
                          "rule: RFM": lambda d, tr: (d.visits.rank(pct=True) + d.value_36m_usd.rank(pct=True) - d.months_inactive.rank(pct=True)).to_numpy(),
                          "rule: cycle-adjusted (least overdue first)": lambda d, tr: -d.inactivity_ratio.to_numpy(),
                          "rule: historical frequency": lambda d, tr: d.visits_per_year.to_numpy()}}
    s = O.TASKS[name]
    extra = {"replacement": {"family": ["family_units", "oldest_age", "newest_age", "max_hours", "product_family"], "F3 CRM pipeline": ["family_open_quotes"]},
             "aftermarket": {}, "ptx": {"family": ["age_years", "engine_hours", "upgrade_popularity", "product_family", "upgrade_product_id"]}}
    if name == "conversion":
        groups = {"F0 opportunity age and stage": ["stage", "age_days", "days_in_stage"], "F1 product and value": ["product_family", "quoted_value_usd"],
                  "F3 CRM pipeline": ["days_to_close_estimate", "estimate_revisions", "dealer_win_rate_12m"],
                  "F4 engagement": ["opp_activity_90d", "opp_demo"], "F5 financing": ["has_financing_offer"]}
    else:
        groups = {k: list(v) for k, v in CUSTOMER_GROUPS.items()}
        for k, v in extra[name].items():
            key = "F2 equipment fleet" if k == "family" else k
            groups[key] = groups.get(key, []) + v
    rule = s["baseline"]
    if name == "conversion":
        rules = {"rule: stage win rate": lambda d, tr: rule(d, tr.groupby("stage").y.mean())}
    else:
        rules = {{"replacement": "rule: age and hours", "aftermarket": "rule: trailing parts spend", "ptx": "rule: popularity x prior upgrades"}[name]: lambda d, tr: rule(d, None)}
    if name == "ptx":
        rules["rule: acreage (compatibility + farm size)"] = lambda d, tr: d.acres.to_numpy(float)
        rules["rule: compatibility only (random order)"] = lambda d, tr: ((pd.util.hash_pandas_object(d[["unit_id", "upgrade_product_id", "as_of"]], index=False) % 10**9) / 1e9).to_numpy()
    cluster = {"replacement": "customer_id", "aftermarket": "customer_id", "ptx": "customer_id", "conversion": "dealer_id"}[name]
    return {"panel": lambda t, end: O.panel(name, t, end), "numeric": s["numeric"], "categorical": s["categorical"], "cluster": cluster, "horizon": s["horizon"],
            "ks": sorted({20, 100, s["k"]}), "k": s["k"], "groups": groups, "rules": rules, "value": "quoted_value_usd" if name == "conversion" else None,
            "segments": {"replacement": ["product_family", "crop_segment"], "aftermarket": ["crop_segment"], "ptx": ["product_family"], "conversion": ["stage", "product_family"]}[name]}


TASK_NAMES = ["risk", "conversion", "aftermarket", "replacement", "ptx", "winback"]
