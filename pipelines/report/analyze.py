"""All numbers in the profiling report are computed here from actual tables (no hand-entered values)."""
import numpy as np
import pandas as pd

START = pd.Timestamp("2022-01-01")
DATE_SUFFIX = ("_on", "_date", "month")


def to_frames(raw: dict) -> dict:
    out = {}
    for t, df in raw.items():
        df = df.copy()
        for c in df.columns:
            if c.endswith(DATE_SUFFIX) or c == "month":
                df[c] = pd.to_datetime(df[c])
            elif df[c].dtype == object and len(df) and df[c].iloc[0].__class__.__name__ == "Decimal":
                df[c] = df[c].astype(float)
        out[t] = df
    return out


def mon(s):
    return s.dt.to_period("M").dt.to_timestamp()


def analyze(T: dict) -> dict:
    R = {}
    rs, ws, tg, opp, ev = T["retail_sale"], T["wholesale_shipment"], T["sales_target"], T["crm_opportunity"], T["crm_stage_event"]
    prod = T["product"].set_index("product_id")
    end = max(rs.sale_date.max(), ws.received_on.max())
    # ---- monthly sales
    inper = ws[ws.received_on >= START]
    m = pd.DataFrame({"retail_usd": rs.groupby(mon(rs.sale_date)).retail_usd.sum(), "retail_units": rs.groupby(mon(rs.sale_date)).size(),
                      "wholesale_usd": inper.groupby(mon(inper.received_on)).invoice_usd.sum(),
                      "wholesale_units": inper.groupby(mon(inper.received_on)).size(),
                      "target_usd": tg.groupby("month").target_retail_usd.sum()}).fillna(0)
    R["monthly"] = m[m.index <= end]
    R["by_family_year"] = (rs.assign(fam=rs.unit_id.map(T["equipment_unit"].set_index("unit_id").product_id).map(prod.product_family),
                                     year=rs.sale_date.dt.year).groupby(["year", "fam"]).retail_usd.sum().unstack().fillna(0))
    # ---- reconciliation (computed from tables, independent of generator totals)
    hist = ws[ws.received_on < START]
    tgt_to_end = tg[tg.month <= end]
    R["recon"] = {
        "retail_net_usd": rs.retail_usd.sum(), "discount_usd": rs.discount_usd.sum(), "list_usd": (rs.retail_usd + rs.discount_usd).sum(),
        "wholesale_in_period_usd": inper.invoice_usd.sum(), "wholesale_in_period_units": len(inper),
        "historical_receipts_usd": hist.invoice_usd.sum(), "historical_receipts_units": len(hist),
        "targets_to_history_end_usd": tgt_to_end.target_retail_usd.sum(), "retail_sales": len(rs), "retail_units_unique": rs.unit_id.nunique(),
        "attainment": rs.retail_usd.sum() / tgt_to_end.target_retail_usd.sum(),
        "sold_units_without_receipt": int((~rs.unit_id.isin(ws.unit_id) & ~rs.unit_id.isin(T["inventory_movement"].query("event_type=='opening'").unit_id)).sum()),
        "sales_before_receipt": int((rs.merge(ws[["unit_id", "received_on"]], on="unit_id").eval("sale_date < received_on")).sum()),
        "duplicate_sale_ids": int(rs.sale_id.duplicated().sum()), "duplicate_units_sold": int(rs.unit_id.duplicated().sum()),
        "negative_money_rows": int((rs.retail_usd < 0).sum() + (ws.invoice_usd < 0).sum() + (T["parts_transaction"].net_usd < 0).sum()),
        "retail_over_wholesale_ratio": rs.retail_usd.sum() / max(inper.invoice_usd.sum(), 1),
    }
    # ---- dealer / territory
    d = T["dealer"].set_index("dealer_id")
    dr = rs.groupby("dealer_id").agg(revenue=("retail_usd", "sum"), units=("sale_id", "size"))
    dt = tg[tg.month <= end].groupby("dealer_id").target_retail_usd.sum()
    dd = d.join(dr).join(dt.rename("target")).fillna({"revenue": 0, "units": 0})
    dd["attainment"] = dd.revenue / dd.target.where(dd.target > 0)
    R["dealers"] = dd.reset_index()
    R["territory"] = dd.groupby("territory_id").agg(revenue=("revenue", "sum"), target=("target", "sum"), dealers=("revenue", "size")).assign(
        attainment=lambda x: x.revenue / x.target).reset_index()
    R["state"] = rs.merge(d.state, left_on="dealer_id", right_index=True).groupby("state").retail_usd.sum().sort_values(ascending=False)
    # ---- CRM
    last = ev.sort_values(["opportunity_id", "sequence"]).groupby("opportunity_id").tail(1).set_index("opportunity_id")
    reached = ev.groupby("stage").opportunity_id.nunique()
    R["crm_reached"] = reached.reindex(["lead", "quote", "negotiation", "won", "lost"]).fillna(0)
    R["crm_final"] = last.stage.value_counts()
    cr = last[last.stage.isin(["won", "lost"])].join(opp.set_index("opportunity_id").created_on)
    cr["days"] = (cr.event_date - cr.created_on).dt.days
    R["crm_days"] = cr[["stage", "days"]]
    R["crm_monthly"] = pd.DataFrame({"created": opp.groupby(mon(opp.created_on)).size(),
                                     "won": last[last.stage == "won"].groupby(mon(last[last.stage == "won"].event_date)).size()}).fillna(0)
    R["crm_paths"] = ev.sort_values(["opportunity_id", "sequence"]).groupby("opportunity_id").stage.agg(" > ".join).value_counts().head(10)
    R["sales_linked_share"] = rs.opportunity_id.notna().mean()
    # ---- customers
    c = T["customer"].set_index("customer_id")
    per = rs.groupby("customer_id").size()
    R["purchases_per_customer"] = per.reindex(c.index).fillna(0).astype(int)
    srt = rs.sort_values(["customer_id", "sale_date"])
    gaps = srt.groupby("customer_id").sale_date.diff().dt.days.dropna()
    R["repeat_gap_days"] = gaps
    R["acres"] = c.acres
    R["crop"] = c.crop_segment.value_counts()
    R["finance_monthly"] = rs.groupby(mon(rs.sale_date)).finance_flag.mean()
    R["discount_pct"] = (rs.discount_usd / (rs.retail_usd + rs.discount_usd)).clip(0, 1)
    # ---- equipment age and utilisation
    eu = T["equipment_unit"].set_index("unit_id")
    own = T["fleet_ownership"]
    active = own[own.end_date.isna()].unit_id
    R["fleet_age_years"] = ((end - eu.loc[eu.index.isin(active), "manufactured_on"]).dt.days / 365.25)
    sr = T["service_record"].merge(eu.manufactured_on, left_on="unit_id", right_index=True)
    sr["age"] = (sr.service_date - sr.manufactured_on).dt.days / 365.25
    sr = sr[sr.age > 0.25]
    sr["hours_per_year"] = sr.engine_hours / sr.age
    R["hours_per_year"] = sr.hours_per_year
    R["hours_vs_age"] = sr[["age", "engine_hours"]].sample(min(6000, len(sr)), random_state=0)
    sr["hours_per_year"] = sr.hours_per_year.astype(float)
    g = sr.groupby("unit_id").hours_per_year.agg(["std", "mean", "count"])
    R["unit_hours_cv"] = float((g[g["count"] > 2]["std"] / g[g["count"] > 2]["mean"]).mean())
    # ---- inventory
    snap = T["inventory_snapshot"]
    lastd = snap.snapshot_date.max()
    cur = snap[snap.snapshot_date == lastd].merge(prod.product_family, left_on="product_id", right_index=True)
    R["stock_age"] = cur[["days_in_stock", "days_at_dealer", "product_family"]]
    R["stock_over_time"] = snap.groupby("snapshot_date").size()
    R["aged_share"] = cur.groupby("product_family").days_in_stock.apply(lambda x: (x > 180).mean())
    # ---- service & parts
    sv, pt = T["service_record"], T["parts_transaction"]
    R["service_types"] = sv.groupby("service_type").agg(visits=("service_id", "size"), labor=("labor_usd", "sum"), mean_labor=("labor_usd", "mean"))
    R["service_monthly"] = sv.groupby(mon(sv.service_date)).labor_usd.sum()
    R["parts_cat"] = pt.groupby("category").agg(lines=("parts_id", "size"), net=("net_usd", "sum"))
    R["parts_monthly"] = pt.groupby(mon(pt.transaction_date)).net_usd.sum()
    R["parts_dist"] = pt.net_usd
    R["labor_dist"] = sv.labor_usd
    R["visits_per_unit_year"] = len(sv) / (own.shape[0] * 4.8)
    # ---- macro
    mc = T["synthetic_macro_scenario"]
    R["macro"] = mc.pivot(index="month", columns="series_id", values="value")
    # ---- dealer-month panel for correlation
    dm = pd.DataFrame({"retail_usd": rs.groupby(["dealer_id", mon(rs.sale_date)]).retail_usd.sum(),
                       "units": rs.groupby(["dealer_id", mon(rs.sale_date)]).size(),
                       "discount_usd": rs.groupby(["dealer_id", mon(rs.sale_date)]).discount_usd.sum(),
                       "wholesale_usd": inper.groupby(["dealer_id", mon(inper.received_on)]).invoice_usd.sum(),
                       "service_labor": sv.groupby(["dealer_id", mon(sv.service_date)]).labor_usd.sum(),
                       "parts_usd": pt.groupby(["dealer_id", mon(pt.transaction_date)]).net_usd.sum(),
                       "opps_created": opp.groupby(["dealer_id", mon(opp.created_on)]).size()})
    dm.index.names = ["dealer_id", "month"]
    dm = dm.join(tg.groupby(["dealer_id", "month"]).target_retail_usd.sum().rename("target_usd"), how="left").fillna(0)
    dm = dm[dm.index.get_level_values("month") <= end]
    dm["attainment"] = (dm.retail_usd / dm.target_usd.where(dm.target_usd > 0))
    R["dealer_month_corr"] = dm.corr(numeric_only=True)
    cm = pd.DataFrame({"acres": c.acres, "purchases": R["purchases_per_customer"],
                       "spend_usd": rs.groupby("customer_id").retail_usd.sum().reindex(c.index).fillna(0),
                       "service_visits": sv.groupby("customer_id").size().reindex(c.index).fillna(0),
                       "parts_usd": pt.groupby("customer_id").net_usd.sum().reindex(c.index).fillna(0),
                       "upgrades": T["upgrade_purchase"].groupby("customer_id").size().reindex(c.index).fillna(0),
                       "opportunities": opp.groupby("customer_id").size().reindex(c.index).fillna(0),
                       "tenure_years": (end - c.registered_on).dt.days.clip(lower=0) / 365.25})
    R["customer_corr"] = cm.corr()
    R["totals"] = {t: len(df) for t, df in T.items()}
    return R
