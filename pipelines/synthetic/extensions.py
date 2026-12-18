"""Schema v2 tables (docs/data/DATA_SCHEMA_V2.md), generated after the core simulation.

All values are SYNTHETIC assumptions. Each process has its own random stream (SeedSequence([seed, 2]).spawn), so adding or
changing a v2 table never moves a draw of the core simulation. Internal conventions match generate.py: dates are integer
days, money is integer cents, ids are positions (formatted to strings on write).

Temporal rules kept here:
- a close-estimate revision is generated only from information available on its effective date (the opportunity is still
  open then); the initial estimate is drawn independently of the eventual outcome;
- engagement activity happens between creation and the last known event of an opportunity;
- financing offers precede the sale they became; unaccepted offers belong to opportunities that did not become sales;
- allocation windows are plans dated before their window; orders record what was requested, filled and cancelled.
"""
import numpy as np
import pandas as pd

ACTIVITY_OUTCOME = {"visit": ["meeting_held", "follow_up_scheduled", "quote_requested"], "call": ["reached", "voicemail", "follow_up_scheduled"],
                    "demo": ["demo_completed", "demo_rescheduled"], "campaign": ["responded", "no_response"],
                    "service_contact": ["reminder_sent", "follow_up_done"]}


def streams(seed: int, n: int = 8):
    return [np.random.default_rng(s) for s in np.random.SeedSequence([seed, 2]).spawn(n)]


def outcome_columns(rng, types):
    """outcome and outcome_status: mostly available; some missing or unknown (no value), service contacts sometimes not applicable."""
    u = rng.random(len(types))
    status = np.where(u < 0.07, "missing", np.where(u < 0.10, "unknown", "available"))
    status = np.where((types == "service_contact") & (u > 0.9), "not_applicable", status)
    out = np.empty(len(types), object)
    for t, opts in ACTIVITY_OUTCOME.items():
        m = types == t
        out[m] = rng.choice(opts, int(m.sum()))
    out = np.where(status == "available", out, None)
    return out, status


def close_estimates(rng, opps: pd.DataFrame, stages: pd.DataFrame, end: int, cfg: dict) -> pd.DataFrame:
    """Append-only revisions. The initial estimate does not depend on the outcome; a revision is written only while the
    opportunity is still open on the revision date (an estimate can slip, or be cleared, but never after the close)."""
    created = opps["created_on"].to_numpy()
    term = stages[stages.stage.isin(["won", "lost"])].groupby("opportunity_id").event_date.min().reindex(range(len(opps))).to_numpy()
    m = cfg["close_estimate_initial_gamma"]
    rows = []
    for i in range(len(opps)):
        c = int(created[i])
        e = c + int(cfg["close_estimate_min_days"] + rng.gamma(m[0], m[1]))
        rows.append((i, c, e))
        closed_at = None if term[i] != term[i] else int(term[i])
        for _ in range(cfg["close_estimate_max_slips"]):
            r = e + int(rng.integers(0, 11))
            if (closed_at is not None and closed_at <= r) or r > end:
                break
            if rng.random() < cfg["close_estimate_clear_probability"]:
                rows.append((i, r, None))
                break
            e = r + int(15 + rng.gamma(2, 20))
            rows.append((i, r, e))
    df = pd.DataFrame(rows, columns=["opportunity_id", "effective_date", "expected_close_on"])
    df = df.sort_values(["effective_date", "opportunity_id"], kind="stable").reset_index(drop=True)
    df["expected_close_on"] = df["expected_close_on"].astype("Int64")
    df["source_kind"] = "synthetic_assumption"
    return df


def activities(rng, opps, stages, service, c_dealer, c_reg, active, start: int, end: int, cfg: dict) -> pd.DataFrame:
    """Opportunity visits/calls/demos between creation and the last stage event; service contacts after a share of service
    visits; campaigns to customers at random. Engagement intensity rises with how far an opportunity progresses (assumption)."""
    n = len(opps)
    depth = stages.groupby("opportunity_id").size().reindex(range(n)).fillna(0).to_numpy()
    last = stages.groupby("opportunity_id").event_date.max().reindex(range(n)).to_numpy()
    created = opps["created_on"].to_numpy()
    last = np.minimum(np.maximum(np.where(np.isnan(last), created + 30, last), created), end)
    k = rng.poisson(cfg["activity_base_per_opportunity"] + cfg["activity_per_stage"] * depth)
    oid = np.repeat(np.arange(n), k)
    dt = created[oid] + np.floor(rng.random(len(oid)) * (last[oid] - created[oid] + 1)).astype(np.int64)
    a1 = pd.DataFrame({"customer_id": opps["customer_id"].to_numpy()[oid], "dealer_id": opps["dealer_id"].to_numpy()[oid], "opportunity_id": oid,
                       "activity_date": dt, "activity_type": rng.choice(["visit", "call", "demo"], len(oid), p=[0.3, 0.5, 0.2])})
    sv = service[rng.random(len(service)) < cfg["service_contact_probability"]]
    a2 = pd.DataFrame({"customer_id": sv["customer_id"].to_numpy(), "dealer_id": sv["dealer_id"].to_numpy(), "opportunity_id": -1,
                       "activity_date": np.minimum(sv["service_date"].to_numpy() + rng.integers(0, 8, len(sv)), end), "activity_type": "service_contact"})
    C = len(c_dealer)
    lo = np.maximum(c_reg, start)
    nc = rng.poisson(cfg["campaigns_per_customer_year"] * (end - lo + 1) / 365.25)
    cc = np.repeat(np.arange(C), nc)
    ct = lo[cc] + np.floor(rng.random(len(cc)) * (end - lo[cc] + 1)).astype(np.int64)
    keep = active(cc, ct)
    a3 = pd.DataFrame({"customer_id": cc[keep], "dealer_id": c_dealer[cc[keep]], "opportunity_id": -1, "activity_date": ct[keep], "activity_type": "campaign"})
    a = pd.concat([a1, a2, a3], ignore_index=True)
    a = a[(a.activity_date >= start) & (a.activity_date <= end)].reset_index(drop=True)
    a["outcome"], a["outcome_status"] = outcome_columns(rng, a.activity_type.to_numpy())
    a["opportunity_id"] = a["opportunity_id"].where(a["opportunity_id"] >= 0, pd.NA).astype("Int64")
    return a.sort_values(["activity_date", "customer_id"], kind="stable").reset_index(drop=True)


def financing(rng, rs, opps, stages, cust_acres, macro_rate, months_of, start: int, end: int, cfg: dict):
    """Executed terms for every financed sale and an offer per financed sale; plus unaccepted offers on a share of other opportunities.
    Returns (financing_offer, sale_columns)."""
    fin = np.flatnonzero(rs["finance_flag"].to_numpy())
    price = (rs["retail_usd"].to_numpy() + rs["discount_usd"].to_numpy())[fin]
    sd = rs["sale_date"].to_numpy()[fin]
    cust = rs["customer_id"].to_numpy()[fin]
    opp = rs["opportunity_id"].fillna(-1).to_numpy(np.int64)[fin]
    created = np.where(opp >= 0, opps["created_on"].to_numpy()[np.maximum(opp, 0)], sd - rng.integers(0, 11, len(fin)))
    created = np.minimum(created, sd)
    eff = np.minimum(np.maximum(created + (rng.random(len(fin)) * np.maximum(sd - created, 0)).astype(np.int64), max(created.min(), start)), sd)
    eff = np.maximum(eff, start)    # opportunities opened in the pre-history burn-in: the offer is first recorded at history start
    rate_pol = np.array([macro_rate[int(m)] for m in months_of(eff)[0]])
    small = cust_acres[cust] < np.median(cust_acres) / 2
    apr = np.clip(rate_pol + cfg["lender_spread_pct"] + rng.normal(0, 0.6, len(fin)) + np.where(small, 0.6, 0.0), 0.9, 14.0).round(2)
    q = pd.qcut(price, 4, labels=False, duplicates="drop")
    probs = np.array([[0.45, 0.35, 0.15, 0.05], [0.30, 0.35, 0.25, 0.10], [0.15, 0.30, 0.35, 0.20], [0.08, 0.22, 0.40, 0.30]])
    term = np.array([rng.choice([36, 48, 60, 72], p=probs[min(int(x), 3)]) for x in q])
    down = np.round(price * rng.uniform(cfg["down_payment_pct"][0], cfg["down_payment_pct"][1], len(fin))).astype(np.int64)
    exp = eff + rng.integers(30, 121, len(fin))
    acc = pd.DataFrame({"opportunity_id": opp, "customer_id": cust, "dealer_id": rs["dealer_id"].to_numpy()[fin], "effective_on": eff, "expires_on": exp,
                        "annual_rate_pct": apr, "term_months": term, "down_payment_usd": down, "status": "accepted", "sale_idx": fin})
    # offers that did not become sales: a share of opportunities without a won outcome
    won = set(stages[stages.stage == "won"].opportunity_id)
    cand = np.array([i for i in range(len(opps)) if i not in won])
    pick = cand[rng.random(len(cand)) < cfg["unaccepted_offer_share"]]
    cr = opps["created_on"].to_numpy()[pick]
    eff2 = np.minimum(np.maximum(cr + rng.integers(0, 61, len(pick)), start), end)
    exp2 = eff2 + rng.integers(30, 121, len(pick))
    rate2 = np.array([macro_rate[int(m)] for m in months_of(eff2)[0]])
    apr2 = np.clip(rate2 + cfg["lender_spread_pct"] + rng.normal(0, 0.6, len(pick)), 0.9, 14.0).round(2)
    price2 = opps["quoted_value_usd"].to_numpy()[pick]
    st = np.where(exp2 > end, "offered", np.where(rng.random(len(pick)) < 0.5, "declined", "expired"))
    off2 = pd.DataFrame({"opportunity_id": pick, "customer_id": opps["customer_id"].to_numpy()[pick], "dealer_id": opps["dealer_id"].to_numpy()[pick],
                         "effective_on": eff2, "expires_on": exp2, "annual_rate_pct": apr2, "term_months": rng.choice([36, 48, 60, 72], len(pick)),
                         "down_payment_usd": np.round(price2 * rng.uniform(cfg["down_payment_pct"][0], cfg["down_payment_pct"][1], len(pick))).astype(np.int64),
                         "status": st, "sale_idx": -1})
    off = pd.concat([acc, off2], ignore_index=True).sort_values(["effective_on", "customer_id"], kind="stable").reset_index(drop=True)
    off["source_kind"] = "synthetic_assumption"
    sale_cols = pd.DataFrame(index=rs.index)
    n = len(rs)
    sale_cols["finance_offer_id"] = pd.array([pd.NA] * n, dtype="Int64")
    sale_cols["finance_rate_pct"] = np.nan
    sale_cols["finance_term_months"] = pd.array([pd.NA] * n, dtype="Int64")
    sale_cols["finance_down_payment_usd"] = pd.array([pd.NA] * n, dtype="Int64")
    sale_cols["finance_effective_on"] = pd.array([pd.NA] * n, dtype="Int64")
    a = off[off.sale_idx >= 0]
    si = a.sale_idx.to_numpy()
    sale_cols.loc[si, "finance_offer_id"] = a.index.to_numpy()
    sale_cols.loc[si, "finance_rate_pct"] = a.annual_rate_pct.to_numpy()
    sale_cols.loc[si, "finance_term_months"] = a.term_months.to_numpy()
    sale_cols.loc[si, "finance_down_payment_usd"] = a.down_payment_usd.to_numpy()
    sale_cols.loc[si, "finance_effective_on"] = rs["sale_date"].to_numpy()[si]
    for c in ("finance_offer_id", "finance_term_months", "finance_down_payment_usd", "finance_effective_on"):
        sale_cols[c] = sale_cols[c].astype("Int64")
    off["expires_on"] = off["expires_on"].where(off["expires_on"] <= end, pd.NA).astype("Int64")   # a still-open offer's expiry is after the snapshot: not recorded (contract bounds dates at history end)
    off = off.drop(columns="sale_idx")
    off["opportunity_id"] = off["opportunity_id"].where(off["opportunity_id"] >= 0, pd.NA).astype("Int64")
    return off, sale_cols


def product_costs(rng, product, launch, list_cents, esc, start: int, end: int, day, cfg: dict) -> pd.DataFrame:
    P = len(product)
    fam = product["product_family"].to_numpy()
    fam_cost = {f: rng.uniform(*cfg["manufacturer_cost_ratio"]) for f in sorted(set(fam))}
    rows = []
    for p in range(P):
        first = max(start, int(launch[p]))
        dates = [first] + [day(f"{y}-01-01") for y in range(2023, 2027) if day(f"{y}-01-01") > first and day(f"{y}-01-01") <= end]
        for d in dates:
            dealer = list_cents[p] * esc(d) * (0.78 if fam[p] == "precision_upgrade" else 0.82)
            manuf = dealer * fam_cost[fam[p]] * rng.normal(1.0, 0.015)
            rows.append((p, d, int(round(manuf)), int(round(dealer))))
    df = pd.DataFrame(rows, columns=["product_id", "effective_date", "manufacturer_cost_usd", "dealer_cost_usd"])
    df = df.sort_values(["effective_date", "product_id"], kind="stable").reset_index(drop=True)
    df["source_kind"] = "synthetic_assumption"
    return df


def dealer_costs(rng, dealer, rs, fam_names, day, years_of, end: int, cfg: dict) -> pd.DataFrame:
    """Per-dealer yearly assumptions. The incentive budget for a year is set from the previous year's realised retail."""
    fixed = {"small": 1_200_000, "medium": 2_400_000, "large": 4_500_000}
    prior = rs.assign(year=years_of(rs["sale_date"].to_numpy())).groupby(["dealer_id", "fam", "year"]).retail_usd.sum()
    rows = []
    for y in range(2022, 2027):
        s, e = day(f"{y}-01-01"), min(day(f"{y}-12-31"), end)
        if s > end:
            continue
        for d in range(len(dealer)):
            rows.append((d, None, s, e, "transport_per_mile", int(round(cfg["transport_usd_per_mile"] * 100 * 1.04 ** (y - 2022) * rng.uniform(0.9, 1.1))), "usd_per_mile"))
            rows.append((d, None, s, e, "fixed_operating_cost", int(round(fixed[dealer["size_band"].iloc[d]] * 100 * 1.03 ** (y - 2022) * rng.uniform(0.85, 1.15))), "usd_per_year"))
            for f, name in enumerate(fam_names):
                last = prior.get((d, f, y - 1), 0)
                if last > 0:
                    rows.append((d, name, s, e, "incentive_budget", int(round(last * cfg["incentive_budget_share"] * rng.uniform(0.6, 1.4))), "usd_per_year"))
    df = pd.DataFrame(rows, columns=["dealer_id", "product_family", "effective_start", "effective_end", "cost_kind", "amount_usd", "unit"])
    df["effective_end"] = df["effective_end"].astype("Int64")
    df["source_kind"] = "synthetic_assumption"
    return df.sort_values(["effective_start", "dealer_id", "cost_kind"], kind="stable").reset_index(drop=True)


def allocation_windows(rng, plan, wk_start, fill, fam_names, day, end: int, carried, cfg: dict) -> pd.DataFrame:
    """Quarterly planned units per dealer and family: the planning view of demand x the supplier's fill rate for that year.
    Planned 20-60 days before the quarter starts; plans are never revised."""
    rows = []
    D = plan.shape[1]
    for y in range(2022, 2027):
        for qs in (1, 4, 7, 10):
            s = day(f"{y}-{qs:02d}-01")
            if s > end:
                continue
            e = min(int(pd.Timestamp(year=y, month=qs + 2, day=1).days_in_month) - 1 + day(f"{y}-{qs + 2:02d}-01"), end)
            wk = (wk_start >= s) & (wk_start <= e)
            if not wk.any():
                continue
            planned_on = s - int(rng.integers(20, 61))
            for d in range(D):
                for f in np.flatnonzero(carried[d]):
                    units = plan[wk, d, f].sum() * fill.get(y, 1.0) * rng.uniform(0.9, 1.1) * cfg["allocation_plan_headroom"]
                    rows.append((d, fam_names[f], planned_on, s, e, int(round(units))))
    df = pd.DataFrame(rows, columns=["dealer_id", "product_family", "planned_on", "window_start", "window_end", "planned_units"])
    df["source_kind"] = "synthetic_assumption"
    return df.sort_values(["window_start", "dealer_id", "product_family"], kind="stable").reset_index(drop=True)


def dealer_orders(rng, rows, end: int, cfg: dict) -> pd.DataFrame:
    df = pd.DataFrame(rows, columns=["order_date", "dealer_id", "product_id", "quantity", "filled_quantity", "filled_on"])
    age = end - df.order_date.to_numpy()
    q, f = df.quantity.to_numpy(), df.filled_quantity.to_numpy()
    open_ = age < cfg["order_cancel_after_days"]           # recent orders are still open: nothing cancelled yet
    canc = np.where(open_, 0, q - f)
    status = np.where(f == q, "filled", np.where(f > 0, "partial", np.where(open_, "submitted", "cancelled")))
    df["cancelled_quantity"] = canc
    df["status"] = status
    df["filled_on"] = df["filled_on"].where(df.filled_quantity > 0, pd.NA).astype("Int64")
    df["source_kind"] = "synthetic_assumption"
    return df.sort_values(["order_date", "dealer_id"], kind="stable").reset_index(drop=True)[
        ["dealer_id", "product_id", "order_date", "quantity", "filled_quantity", "cancelled_quantity", "status", "filled_on", "source_kind"]]
