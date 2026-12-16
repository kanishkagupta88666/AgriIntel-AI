"""Report sections for schema v2 tables (financing, profitability, allocation, engagement, launches) and the scenario gate.

Every number is computed from the candidate Parquet files; nothing is typed in.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from pipelines.report.build_report import CAT, fig_html, tbl


def _rd(d: Path, name: str, **kw) -> pd.DataFrame:
    return pd.read_parquet(d / f"{name}.parquet", **kw)


def _dt(s):
    return pd.to_datetime(s)


def section_financing(d: Path) -> str:
    rs, fo, mc = _rd(d, "retail_sale"), _rd(d, "financing_offer"), _rd(d, "synthetic_macro_scenario")
    pc, ws, eu, pr = _rd(d, "product_cost"), _rd(d, "wholesale_shipment"), _rd(d, "equipment_unit"), _rd(d, "product")
    rs["retail_usd"], rs["discount_usd"] = rs.retail_usd.astype(float), rs.discount_usd.astype(float)
    out = []
    acc = fo[fo.status == "accepted"].assign(month=lambda x: _dt(x.effective_on).dt.to_period("M").dt.to_timestamp())
    m = acc.groupby("month").annual_rate_pct.mean()
    pol = mc[mc.series_id == "synthetic_interest_rate_pct"].assign(month=lambda x: _dt(x.month)).set_index("month").value
    f = go.Figure([go.Scatter(x=m.index, y=m.values, name="Mean accepted offer rate (%)", line=dict(color=CAT[0])),
                   go.Scatter(x=pol.index, y=pol.values, name="Synthetic policy rate (%)", line=dict(color=CAT[1], dash="dot"))])
    f.update_yaxes(title="percent")
    out.append(fig_html(f, 340, "Offer rates follow the policy rate plus a spread", "Offers are priced as policy rate + lender spread + noise (+0.6 for small farms). Synthetic assumption, not market data."))
    share = rs.groupby(_dt(rs.sale_date).dt.year).finance_flag.mean() * 100
    b = go.Figure(go.Bar(x=share.index.astype(str), y=share.values, marker_color=CAT[0]))
    b.update_yaxes(title="% of retail sales financed")
    out.append(fig_html(b, 300, "Financed share of retail sales by year"))
    fin = rs[rs.finance_flag].merge(fo, left_on="finance_offer_id", right_on="offer_id")
    pct = (fin.finance_down_payment_usd.astype(float) / (fin.retail_usd + fin.discount_usd) * 100)
    h1 = go.Figure(go.Histogram(x=pct, nbinsx=40, marker_color=CAT[2]))
    h1.update_xaxes(title="down payment, % of list price")
    h2 = go.Figure(go.Bar(x=fin.term_months.value_counts().sort_index().index.astype(str), y=fin.term_months.value_counts().sort_index().values, marker_color=CAT[3]))
    h2.update_xaxes(title="term (months)")
    out.append('<div class="grid">' + fig_html(h1, 300, "Down payment share") + fig_html(h2, 300, "Executed terms") + "</div>")
    st = fo.status.value_counts()
    out.append("<h4>Offer outcomes</h4>" + tbl(st.rename("offers").reset_index().rename(columns={"index": "status", "status": "status"})) +
               f"<p>{len(fo):,} offers; {int((fo.status == 'accepted').sum()):,} became retail sales (every financed sale resolves to exactly one accepted offer). "
               f"The rest were declined, expired or are still open at the end of history. Open offers carry no expiry date (the contract bounds dates at history end).</p>")
    # profitability
    pcc = pc.assign(effective_date=_dt(pc.effective_date), manufacturer_cost_usd=pc.manufacturer_cost_usd.astype(float), dealer_cost_usd=pc.dealer_cost_usd.astype(float)).sort_values("effective_date")
    sold = rs.merge(eu[["unit_id", "product_id"]], on="unit_id").assign(sale_date=lambda x: _dt(x.sale_date)).sort_values("sale_date")
    sold = pd.merge_asof(sold, pcc[["product_id", "effective_date", "dealer_cost_usd"]], left_on="sale_date", right_on="effective_date", by="product_id")
    sold = sold.merge(pr[["product_id", "product_family"]], on="product_id")
    sold["margin"] = sold.retail_usd - sold.dealer_cost_usd
    g = sold.groupby("product_family").agg(revenue=("retail_usd", "sum"), margin=("margin", "sum"), units=("unit_id", "size"))
    g["dealer gross margin %"] = g.margin / g.revenue * 100
    pf = go.Figure(go.Bar(x=g.index, y=g["dealer gross margin %"], marker_color=CAT[2]))
    pf.update_yaxes(title="% of retail revenue")
    out.append(fig_html(pf, 320, "Dealer gross margin by product family (retail price minus effective dealer cost)",
                        "Dealer cost = the effective-dated product_cost row at the sale date. Fixed operating cost, transport and incentives are separate assumptions in dealer_cost_assumption and are not subtracted here."))
    ws2 = ws.merge(eu[["unit_id", "product_id"]], on="unit_id").assign(received_on=lambda x: _dt(x.received_on), invoice_usd=lambda x: x.invoice_usd.astype(float)).sort_values("received_on")
    ws2 = pd.merge_asof(ws2, pcc[["product_id", "effective_date", "manufacturer_cost_usd"]], left_on="received_on", right_on="effective_date", by="product_id").merge(pr[["product_id", "product_family"]], on="product_id")
    mm = ws2.groupby("product_family").apply(lambda x: (x.invoice_usd.sum() - x.manufacturer_cost_usd.sum()) / x.invoice_usd.sum() * 100, include_groups=False)
    pm = go.Figure(go.Bar(x=mm.index, y=mm.values, marker_color=CAT[1]))
    pm.update_yaxes(title="% of wholesale invoice")
    out.append(fig_html(pm, 320, "Manufacturer gross margin by product family (wholesale invoice minus manufacturer cost)",
                        "Manufacturer and dealer cost are distinct measures; the manufacturer margin uses manufacturer_cost_usd only."))
    dca = _rd(d, "dealer_cost_assumption")
    dca["amount_usd"] = dca.amount_usd.astype(float)
    sold["year"] = sold.sale_date.dt.year
    dm = sold.groupby(["dealer_id", "year"]).margin.sum().reset_index()
    fx = dca[dca.cost_kind == "fixed_operating_cost"].assign(year=lambda x: _dt(x.effective_start).dt.year)[["dealer_id", "year", "amount_usd"]]
    cov = dm.merge(fx, on=["dealer_id", "year"])
    cov = cov[cov.year.between(2022, 2025)]
    cov["coverage"] = cov.margin / cov.amount_usd
    cb = go.Figure(go.Box(y=cov.coverage, x=cov.year.astype(str), marker_color=CAT[0]))
    cb.update_yaxes(title="vehicle gross margin / fixed operating cost", range=[0, min(cov.coverage.quantile(0.99) * 1.1, 60)])
    out.append(fig_html(cb, 320, "Does vehicle gross margin cover dealer fixed operating cost? (full years)",
                        "Retail vehicle margin only; parts and service revenue are excluded, so coverage above 1 is not required for the data to be coherent. Distribution shown, not tuned."))
    out.append(f"<p>Median coverage ratio {cov.coverage.median():.2f}; {100 * (cov.coverage < 1).mean():.0f}% of dealer-years below 1 (before parts and service income).</p>")
    return "".join(out)


def section_allocation(d: Path) -> str:
    aw, do, ws, eu, pr = _rd(d, "allocation_window"), _rd(d, "dealer_order"), _rd(d, "wholesale_shipment"), _rd(d, "equipment_unit"), _rd(d, "product")
    out = []
    ws = ws.merge(eu[["unit_id", "product_id"]], on="unit_id").merge(pr[["product_id", "product_family"]], on="product_id")
    ws["q"] = _dt(ws.received_on).dt.to_period("Q").astype(str)
    aw["q"] = _dt(aw.window_start).dt.to_period("Q").astype(str)
    plan = aw.groupby("q").planned_units.sum()
    act = ws[_dt(ws.received_on) >= "2022-01-01"].groupby("q").size()
    qs = sorted(set(plan.index) & set(act.index))
    f = go.Figure([go.Bar(x=qs, y=plan.reindex(qs).values, name="Allocation planned units", marker_color=CAT[3]), go.Bar(x=qs, y=act.reindex(qs).values, name="Units received (wholesale)", marker_color=CAT[0])])
    f.update_layout(barmode="group")
    out.append(fig_html(f, 340, "Planned allocation vs units actually received, by quarter", "Allocation windows are plans (never revised). The supplier fill rate for each year is built into the plan, so 2025 shows the supply-constrained level when fill is below 1."))
    do["year"] = _dt(do.order_date).dt.year
    fr = do.groupby("year").agg(requested=("quantity", "sum"), filled=("filled_quantity", "sum"), cancelled=("cancelled_quantity", "sum"))
    fr["fill rate"] = fr.filled / fr.requested
    b = go.Figure(go.Bar(x=fr.index.astype(str), y=fr["fill rate"] * 100, marker_color=CAT[2]))
    b.update_yaxes(title="% of requested units filled", range=[0, 100])
    out.append(fig_html(b, 300, "Order fill rate by year (requested replenishment vs units shipped)"))
    st = do.groupby(["year", "status"]).size().unstack(fill_value=0)
    s = go.Figure([go.Bar(x=st.index.astype(str), y=st[c].values, name=c) for c in st.columns])
    s.update_layout(barmode="stack")
    out.append(fig_html(s, 300, "Order status by year", "'submitted' orders are recent and still open at the end of history; older unfilled quantity is recorded as cancelled only after the cancellation window."))
    lt = (_dt(do.filled_on) - _dt(do.order_date)).dt.days.dropna()
    h = go.Figure(go.Histogram(x=lt, nbinsx=40, marker_color=CAT[6]))
    h.update_xaxes(title="days from order to last receipt")
    out.append(fig_html(h, 300, "Order lead time"))
    out.append("<h4>Totals</h4>" + tbl(fr.reset_index()))
    return "".join(out)


def section_engagement(d: Path) -> str:
    a, ce, op, ev = _rd(d, "crm_activity"), _rd(d, "crm_close_estimate"), _rd(d, "crm_opportunity"), _rd(d, "crm_stage_event")
    out = []
    a["month"] = _dt(a.activity_date).dt.to_period("M").dt.to_timestamp()
    t = a.groupby(["month", "activity_type"]).size().unstack(fill_value=0)
    f = go.Figure([go.Scatter(x=t.index, y=t[c], name=c, stackgroup="a") for c in t.columns])
    out.append(fig_html(f, 340, "CRM engagement activity per month", "Opportunity visits/calls/demos fall between creation and the last stage event; service contacts follow a share of service visits; campaigns are independent of opportunities."))
    last = ev.sort_values(["opportunity_id", "sequence"]).groupby("opportunity_id").tail(1).set_index("opportunity_id").stage
    n = a[a.opportunity_id.notna()].groupby("opportunity_id").size().reindex(op.opportunity_id).fillna(0)
    per = n.groupby(last.reindex(n.index).fillna("open").where(last.reindex(n.index).isin(["won", "lost"]), "open")).mean()
    out.append("<h4>Mean activities per opportunity by final stage</h4>" + tbl(per.rename("activities").reset_index().rename(columns={"opportunity_id": "final stage", "stage": "final stage"})) +
               "<p class=note>Engagement intensity is generated to rise with how far an opportunity progresses (design assumption). A model using it must use only activities dated on or before its origin.</p>")
    st = a.outcome_status.value_counts()
    out.append("<h4>Activity outcome status</h4>" + tbl(st.rename("activities").reset_index().rename(columns={"index": "status", "outcome_status": "status"})))
    k = ce.groupby("opportunity_id").size()
    h = go.Figure(go.Bar(x=k.value_counts().sort_index().index.astype(str), y=k.value_counts().sort_index().values, marker_color=CAT[0]))
    h.update_xaxes(title="close-date estimates recorded for an opportunity")
    out.append(fig_html(h, 300, "How often an expected close date is revised"))
    won = ev[ev.stage == "won"].set_index("opportunity_id").event_date
    final = ce.dropna(subset=["expected_close_on"]).assign(effective_date=lambda x: _dt(x.effective_date)).sort_values("effective_date").groupby("opportunity_id").tail(1).set_index("opportunity_id")
    err = (_dt(won) - _dt(final.expected_close_on.reindex(won.index))).dt.days.dropna()
    e = go.Figure(go.Histogram(x=err.clip(-200, 300), nbinsx=60, marker_color=CAT[1]))
    e.update_xaxes(title="actual close minus last expected close (days)")
    out.append(fig_html(e, 300, "Won deals: how wrong the last recorded expected close date was", f"n={len(err):,}; median {err.median():.0f} days. Estimates are generated without knowledge of the outcome and stop once the deal closes."))
    sub = (op.quoted_product_id != op.product_id)
    out.append(f"<h4>Product substitution</h4><p>{sub.mean() * 100:.1f}% of opportunities end on a different product than quoted ({(sub.sum()):,} of {len(op):,}); substitution happens only when the deal is won with a different unit.</p>")
    return "".join(out)


def section_launches(d: Path) -> str:
    pr, eu, rs, ws = _rd(d, "product"), _rd(d, "equipment_unit"), _rd(d, "retail_sale"), _rd(d, "wholesale_shipment")
    new = pr[_dt(pr.launched_on) > "2022-01-01"][["product_id", "product_family", "brand", "launched_on"]]
    sold = rs.merge(eu[["unit_id", "product_id"]], on="unit_id").merge(new, on="product_id")
    sold["weeks"] = ((_dt(sold.sale_date) - _dt(sold.launched_on)).dt.days // 28)
    f = go.Figure()
    for i, (pid, grp) in enumerate(sold.groupby("product_id")):
        c = grp.groupby("weeks").size().cumsum()
        f.add_trace(go.Scatter(x=c.index * 4, y=c.values, name=f"{pid} ({grp.product_family.iloc[0]})", mode="lines"))
    f.update_xaxes(title="weeks since launch")
    f.update_yaxes(title="cumulative retail units")
    sh = ws.merge(eu[["unit_id", "product_id"]], on="unit_id").merge(new, on="product_id")
    early = (_dt(sh.shipped_on) < _dt(sh.launched_on)).sum()
    return (fig_html(f, 360, "Cold start: cumulative retail units since launch, products launched inside history") + "<h4>Launch dates</h4>" + tbl(new.assign(units_sold=new.product_id.map(sold.groupby("product_id").size()).fillna(0).astype(int))) +
            f"<p>Shipments of a product before its launch date: <b>{int(early)}</b>. Products not launched in history carry a synthetic pre-history launch date (2015–2020); unknown is never promoted to pre-history availability by consumers.</p>")


def section_scenarios(path: Path) -> str:
    r = json.loads(path.read_text())
    rows, ch = [], []
    for k, v in r.items():
        if "validation" in v:
            rows.append({"scenario": k, "validator": v["validation"]["validator_summary"].split(" elapsed")[0], "reconcile": v["validation"]["reconcile_passed"], **{kk: vv for kk, vv in (v.get("vs_base") or {}).items()}})
        else:
            rows.append({"scenario": k, "validator": v["status"], "reconcile": "", "note": v["reason"]})
    df = pd.DataFrame(rows)
    f = go.Figure()
    for col, c in (("retail_units_2025_pct", 0), ("wholesale_units_2025_pct", 1), ("finance_share_2025_points", 2)):
        if col in df:
            f.add_trace(go.Bar(x=df.scenario, y=df[col], name=col, marker_color=CAT[c]))
    f.update_layout(barmode="group")
    out = [fig_html(f, 380, "Observed response vs the unchanged base (dev scale, seed 42)", "Percent change in 2025 units, or percentage-point change in 2025 financed share. S7 is evaluated separately (anomaly labels)."), tbl(df)]
    s7 = r["S7_injected_anomalies"]["rule_check"]
    out.append(f"<h4>S7 injected anomalies</h4><p>{s7['injected']} labelled dealer-month demand shocks; a simple rolling z-score rule ({s7['rule']}) recovered {s7['injected_found']} of {s7['injected']} (recall {s7['recall']:.2f}, precision {s7['precision']:.2f}). This only shows the labels are findable by a transparent rule; it is not a model result.</p>")
    return "".join(out)
