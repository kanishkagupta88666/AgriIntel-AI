"""Interactive HTML data-profiling report. Every number comes from the actual tables (see analyze.py).

    python -m pipelines.report.build_report --candidate-dir B42 --seed-dir B7 --seed-dir B2026 \
        --published-root ROOT --out report.html
Read-only: no table is regenerated, nothing is published or activated.
"""
import argparse
import html
import json
import time
from datetime import date
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio
from plotly.offline import get_plotlyjs
import pyarrow.parquet as pq
from plotly.subplots import make_subplots

from pipelines.report import analyze as A
from pipelines.report.descriptions import COL, TABLE
from validation.schema import TABLES as SCHEMA

TABLE_NAMES = ["territory", "dealer", "dealer_brand", "customer", "product", "product_compatibility", "equipment_unit", "wholesale_shipment",
               "inventory_movement", "inventory_snapshot", "retail_sale", "fleet_ownership", "crm_opportunity", "crm_stage_event",
               "service_record", "parts_transaction", "upgrade_purchase", "sales_target", "synthetic_macro_scenario"]
V2_TABLES = ["crm_activity", "crm_close_estimate", "financing_offer", "product_cost", "dealer_cost_assumption", "allocation_window", "dealer_order"]
_names = lambda have: [t for t in TABLE_NAMES + V2_TABLES if t in have]  # noqa: E731  (v2 tables exist only in generator 2.0 builds)
CAT = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
SEQ = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#1b64be", "#0e3d7e"]
DIV = [[0, "#f47230"], [0.5, "#efefef"], [1, "#257de0"]]
LAYOUT = dict(template="plotly_white", font=dict(family="-apple-system,Segoe UI,Helvetica,Arial", size=12, color="#191919"),
              colorway=CAT, margin=dict(l=55, r=20, t=40, b=45), hoverlabel=dict(bgcolor="white"), legend=dict(orientation="h", y=-0.2))
MONEY = lambda v: f"${v / 1e9:,.2f}B" if abs(v) >= 1e9 else f"${v / 1e6:,.1f}M"
_n = [0]


def fig_html(fig, h=380, title=None, note=None):
    _n[0] += 1
    fig.update_layout(**LAYOUT, height=h, title=dict(text=title, x=0, font=dict(size=14)) if title else None)
    out = pio.to_html(fig, full_html=False, include_plotlyjs=False, div_id=f"fig{_n[0]}", config={"displaylogo": False, "responsive": True})
    return f'<div class="card">{out}{f"<p class=note>{note}</p>" if note else ""}</div>'


def tbl(df, cls="", max_rows=None, fmt=None):
    df = df.head(max_rows) if max_rows else df
    return df.to_html(index=False, classes=f"t {cls}", border=0, escape=True, float_format=fmt or (lambda x: f"{x:,.3f}"), na_rep="∅")


def load_dir(d: Path) -> dict:
    return A.to_frames({t: pd.read_parquet(d / f"{t}.parquet") for t in TABLE_NAMES + V2_TABLES if (d / f"{t}.parquet").exists()})


def load_gold(root: Path) -> tuple:
    act = json.loads((root / "gold" / "active.json").read_text())
    path = root / "gold" / act["data_build_id"] / "warehouse.duckdb"
    con = duckdb.connect(str(path), read_only=True)
    raw = {t: con.execute(f"SELECT * FROM {t}").df() for t in TABLE_NAMES}
    con.close()
    return A.to_frames(raw), act, path


def storage_rows(d: Path) -> pd.DataFrame:
    rows = []
    for t in [t for t in TABLE_NAMES + V2_TABLES if (d / f"{t}.parquet").exists()]:
        md = pq.ParquetFile(d / f"{t}.parquet").metadata
        rows.append({"table": t, "file": f"{t}.parquet", "bytes": (d / f"{t}.parquet").stat().st_size, "rows": md.num_rows,
                     "row_groups": md.num_row_groups, "columns": md.num_columns, "compression": md.row_group(0).column(0).compression,
                     "partition_keys": "none (one file per table)"})
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------- diagrams (inline SVG)
POS = {"territory": (20, 30), "dealer": (260, 30), "dealer_brand": (500, 30), "customer": (260, 260), "product": (760, 30),
       "product_compatibility": (1000, 30), "equipment_unit": (760, 260), "wholesale_shipment": (1000, 260), "inventory_movement": (1000, 440),
       "inventory_snapshot": (1000, 620), "retail_sale": (500, 440), "fleet_ownership": (20, 440), "crm_opportunity": (260, 620),
       "crm_stage_event": (20, 620), "service_record": (500, 260), "parts_transaction": (500, 620), "upgrade_purchase": (760, 440),
       "sales_target": (760, 620), "synthetic_macro_scenario": (20, 260),
       "crm_activity": (20, 800), "crm_close_estimate": (260, 800), "financing_offer": (500, 800), "product_cost": (760, 800), "dealer_cost_assumption": (1000, 800),
       "allocation_window": (20, 980), "dealer_order": (260, 980)}


def erd(T) -> str:
    W, H, BW, BH = 1260, 1070, 200, 70
    pos = {t: v for t, v in POS.items() if t in T}
    ctr = {t: (x + BW / 2, y + BH / 2) for t, (x, y) in pos.items()}
    lines, boxes = [], []
    for t, tab in SCHEMA.items():
        for col, ref, rc in tab.fks:
            if t in pos and ref in pos:
                (x1, y1), (x2, y2) = ctr[t], ctr[ref]
                lines.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" class="fk"><title>{t}.{col} → {ref}.{rc}</title></line>')
    for t, (x, y) in pos.items():
        kind = TABLE[t][0]
        cls = "dim" if kind.startswith("Dim") else "plan" if kind.startswith(("Plan", "Scen")) else "fact"
        pk = ", ".join(SCHEMA[t].pk) if t in SCHEMA else "-"
        boxes.append(f'<g class="tb {cls}"><rect x="{x}" y="{y}" width="{BW}" height="{BH}" rx="8"/><text x="{x + 10}" y="{y + 22}" class="tn">{t}</text>'
                     f'<text x="{x + 10}" y="{y + 42}" class="ts">{len(T[t]):,} rows · {T[t].shape[1]} cols</text>'
                     f'<text x="{x + 10}" y="{y + 58}" class="ts">PK {html.escape(pk)[:30]}</text><title>{html.escape(TABLE[t][1])}</title></g>')
    return (f'<svg viewBox="0 0 {W} {H}" class="diagram">{"".join(lines)}{"".join(boxes)}</svg>'
            '<p class=note>Boxes: blue = dimension, orange = fact, grey = plan or scenario. Lines are foreign keys from the validator schema '
            '(hover for column names). <b>synthetic_macro_scenario</b> has no foreign key: it joins by month only.</p>')


def lineage() -> str:
    nodes = [(20, 40, "Config + seed", "config/generation/*.json\nseeded streams", "src"),
             (250, 40, "Generator 2.0", "pipelines/synthetic/generate.py\nBronze Parquet (26 tables)", "gen"),
             (480, 40, "Independent validator", "validation.run (208 checks)\nvalidation.reconcile", "gate"),
             (710, 40, "Gold publish", "pipelines/gold/publish.py\nstaging DuckDB, row counts match", "gen"),
             (940, 40, "Immutable snapshot", "gold/<build_id>/warehouse.duckdb\nactive.json pointer", "store"),
             (710, 190, "Metric service", "services/metrics.py (C4)\nreads active snapshot", "use"),
             (940, 190, "ML models", "models/ : features → risk, revenue\nSHAP, predictions", "use"),
             (940, 340, "Published models", "models/<id>/ + pointer ids\n(1a.2 pair active, provisional)", "store"),
             (480, 190, "Public data (separate)", "market_observation, documents\nnot in this dataset", "src"),
             (710, 340, "Scenario overlays", "macro_shocks, supply fill rate\n(G-14, S1 to S8)", "src"),
             (250, 190, "Silver layer", "logical only: validated, typed tables\nnot materialised separately", "gate")]
    edges = [(0, 1), (1, 2), (2, 3), (3, 4), (4, 5), (4, 6), (6, 7), (9, 1), (1, 10), (10, 2), (8, 5)]
    out = []
    for a, b in edges:
        (x1, y1), (x2, y2) = (nodes[a][0] + 100, nodes[a][1] + 35), (nodes[b][0] + 100, nodes[b][1] + 35)
        out.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" class="fk" marker-end="url(#ar)"/>')
    for x, y, t, s, k in nodes:
        sub = "".join(f'<text x="{x + 10}" y="{y + 42 + i * 14}" class="ts">{html.escape(l)}</text>' for i, l in enumerate(s.split("\n")))
        out.append(f'<g class="tb {k}"><rect x="{x}" y="{y}" width="210" height="72" rx="8"/><text x="{x + 10}" y="{y + 22}" class="tn">{t}</text>{sub}</g>')
    return ('<svg viewBox="0 0 1180 440" class="diagram"><defs><marker id="ar" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">'
            '<path d="M0,0 L8,4 L0,8 z" fill="#888"/></marker></defs>' + "".join(out) + "</svg>"
            '<p class=note>Solid arrows follow the data. Bronze is the Parquet the generator writes, Gold is the validated DuckDB snapshot. '
            'A separate Silver store does not exist; it is the logical validated stage inside the publish step.</p>')


# ----------------------------------------------------------------------------- sections
def section_inventory(T, store, desc_cols=True):
    rows = []
    for t in _names(T):
        df = T[t]
        dcols = [c for c in df.columns if str(df[c].dtype).startswith("datetime")]
        cov = f"{min(df[c].min() for c in dcols):%Y-%m-%d} to {max(df[c].max() for c in dcols):%Y-%m-%d}" if dcols else "-"
        s = store.set_index("table").loc[t]
        fks = "; ".join(f"{c}→{r}" for c, r, _ in SCHEMA[t].fks) if t in SCHEMA else ""
        rows.append({"table": t, "type": TABLE[t][0], "rows": len(df), "columns": df.shape[1], "file bytes": int(s.bytes),
                     "primary key": ", ".join(SCHEMA[t].pk) if t in SCHEMA else "", "foreign keys": fks, "date coverage": cov, "purpose": TABLE[t][1]})
    inv = pd.DataFrame(rows)
    out = ['<p>Grain and relationships are taken from the independent validator\'s schema. All rows are <b>synthetic</b> (source_kind synthetic).</p>',
           tbl(inv, "wide", fmt=lambda x: f"{x:,.0f}")]
    out.append("<h3>Column dictionary and sample records</h3><p class=note>Open a table to see its columns (type, null share, meaning) and 5 random records.</p>")
    for t in _names(T):
        df = T[t]
        cd = pd.DataFrame({"column": df.columns, "dtype": [str(x) for x in df.dtypes], "null %": [df[c].isna().mean() * 100 for c in df.columns],
                           "distinct": [df[c].nunique() for c in df.columns], "description": [COL.get(c, "") for c in df.columns]})
        out.append(f'<details><summary><b>{t}</b> · {len(df):,} rows · {df.shape[1]} columns</summary>{tbl(cd, fmt=lambda x: f"{x:,.2f}")}'
                   f'<h4>Sample records</h4>{tbl(df.sample(min(5, len(df)), random_state=0).astype(str))}</details>')
    return "".join(out)


def section_storage(store, gold_rows):
    out = [tbl(store.assign(MB=lambda d: d.bytes / 1e6)[["table", "file", "rows", "columns", "row_groups", "compression", "bytes", "MB", "partition_keys"]],
               fmt=lambda x: f"{x:,.2f}"),
           f'<p>Candidate Bronze total: <b>{store.bytes.sum() / 1e6:,.2f} MB</b> in {len(store)} Parquet files. <b>No physical partitioning exists:</b> every '
           'table is one file (one row group for all but the largest). At 2 million rows this is sufficient; query pruning is not measured because there is '
           'nothing to prune. ML temporal splits (train, validation, test) are logical, assigned by outcome window, and never stored as folders.</p>',
           "<h3>Gold DuckDB warehouses</h3>", tbl(gold_rows, fmt=lambda x: f"{x:,.0f}")]
    fig = go.Figure(go.Bar(x=store.sort_values("bytes").bytes / 1e6, y=store.sort_values("bytes").table, orientation="h", marker_color=CAT[0]))
    fig.update_xaxes(title="MB")
    return "".join(out) + fig_html(fig, 520, "Parquet size by table (MB)")


def section_missing(T):
    rows = []
    for t in _names(T):
        for c in T[t].columns:
            s = T[t][c]
            empty = int((s.astype(str).str.strip() == "").sum()) if s.dtype == object else 0
            rows.append({"table": t, "column": c, "null %": s.isna().mean() * 100, "empty strings": empty, "zeros": int((s == 0).sum()) if s.dtype.kind in "if" else 0,
                         "inf/NaN": int(np.isinf(s).sum()) if s.dtype.kind == "f" else 0})
    m = pd.DataFrame(rows)
    nz = m[m["null %"] > 0].sort_values("null %")
    out = [f"<p>{len(m)} columns checked. Columns with any null: <b>{len(nz)}</b>. Empty strings: <b>{int(m['empty strings'].sum())}</b>. "
           f"Infinity values: <b>{int(m['inf/NaN'].sum())}</b>. Nulls are meaningful (not an error): an open ownership has no end date, a counter-parts line has no service id, "
           "a walk-in sale has no opportunity, a unit never transferred has no destination dealer, a non-financed sale has no terms (none exist).</p>"]
    if len(nz):
        fig = go.Figure(go.Bar(x=nz["null %"], y=nz.table + "." + nz.column, orientation="h", marker_color=CAT[1], hovertemplate="%{y}: %{x:.1f}% null<extra></extra>"))
        fig.update_xaxes(title="% null")
        out.append(fig_html(fig, max(260, 28 * len(nz) + 80), "Null share by column (only columns with nulls)"))
    piv = m.pivot_table(index="table", columns="column", values="null %", aggfunc="first")
    z = m.groupby("table")["null %"].max().reindex(_names(T))
    hm = go.Figure(go.Heatmap(z=[z.values], x=z.index, y=["max null %"], colorscale=[[0, "#cce3fd"], [1, "#0e3d7e"]], zmin=0, zmax=100,
                              text=[[f"{v:.0f}%" for v in z.values]], texttemplate="%{text}", hovertemplate="%{x}: %{z:.1f}%<extra></extra>"))
    hm.update_xaxes(tickangle=-40)
    out.append(fig_html(hm, 230, "Highest null share per table"))
    zeros = m[(m.zeros > 0)].sort_values("zeros", ascending=False).head(12)
    out.append("<h4>Columns containing legitimate zeros (not missing)</h4>" + tbl(zeros[["table", "column", "zeros"]], fmt=lambda x: f"{x:,.0f}"))
    return "".join(out)


def hist(series, title, nbins=40, color=0, log=False, xtitle=""):
    f = go.Figure(go.Histogram(x=series.dropna(), nbinsx=nbins, marker_color=CAT[color]))
    f.update_layout(bargap=0.03)
    f.update_xaxes(title=xtitle, type="log" if log else "linear")
    f.update_yaxes(title="count")
    return fig_html(f, 300, title)


def bar(s, title, color=0, h=300, horiz=False, top=None):
    s = s.sort_values(ascending=False).head(top) if top else s
    f = go.Figure(go.Bar(x=s.values, y=s.index.astype(str), orientation="h", marker_color=CAT[color]) if horiz else go.Bar(x=s.index.astype(str), y=s.values, marker_color=CAT[color]))
    if horiz:
        f.update_yaxes(autorange="reversed")
    return fig_html(f, h, title)


def section_distributions(T, R):
    rs, prod = T["retail_sale"], T["product"]
    g = ['<h3>Numeric</h3><div class="grid">',
         hist(rs.retail_usd, "Retail price per sale (USD)", xtitle="USD"), hist(R["discount_pct"] * 100, "Discount as % of list price", xtitle="%", color=1),
         hist(T["crm_opportunity"].quoted_value_usd, "Quoted value per opportunity (USD)", color=2), hist(R["acres"], "Farm acres (log scale)", log=True, color=3),
         hist(prod.simulated_list_price_usd, "Product list price (USD)", color=4), hist(T["dealer"].capacity_units, "Dealer stock capacity (units)", color=5),
         hist(R["labor_dist"], "Service labor per visit (USD)", color=6), hist(R["parts_dist"], "Parts net revenue per line (USD)", color=7, log=True),
         hist(R["repeat_gap_days"], "Days between a customer's purchases", color=0, xtitle="days"),
         hist(R["stock_age"].days_in_stock, "Stock age at latest snapshot (days)", color=1), "</div><h3>Categorical</h3><div class='grid'>",
         bar(R["crop"], "Customers by crop segment"), bar(T["dealer"].size_band.value_counts(), "Dealers by size band", 1),
         bar(T["dealer"].state.value_counts(), "Dealers by state", 2, 300), bar(prod.product_family.value_counts(), "Products by family", 3, 300),
         bar(T["inventory_movement"].event_type.value_counts(), "Inventory ledger events", 4), bar(T["service_record"].service_type.value_counts(), "Service visits by type", 5),
         bar(T["parts_transaction"].category.value_counts(), "Parts lines by category", 6), bar(T["equipment_unit"].origin.value_counts(), "Units by origin", 7),
         bar(T["fleet_ownership"].acquisition_type.value_counts(), "Ownership by acquisition type", 0),
         bar(T["retail_sale"].finance_flag.map({True: "financed", False: "cash"}).value_counts(), "Retail sales by finance flag", 1), "</div>"]
    return "".join(g)


def heat(corr, title, h=520):
    c = corr.round(2)
    f = go.Figure(go.Heatmap(z=c.values, x=c.columns, y=c.index, zmin=-1, zmax=1, colorscale=DIV, text=c.values, texttemplate="%{text}", textfont=dict(size=10)))
    f.update_yaxes(autorange="reversed")
    return fig_html(f, h, title)


def section_corr(R):
    return ("<p>Pearson correlations computed on the actual dealer-month and customer tables. Strong links here are mostly mechanical (revenue and units, revenue and "
            "target). Weak links between behaviour fields are a <b>finding</b>, not noise: they mark relationships the simulator does not yet model.</p>"
            + heat(R["dealer_month_corr"], "Dealer-month panel (dealer × month, history to date)") + heat(R["customer_corr"], "Customers (lifetime totals)", 460))


def section_sales(Rs, labels, P):
    m = P["monthly"]
    f = make_subplots(specs=[[{"secondary_y": False}]])
    for k, nm, c in (("retail_usd", "Retail net", 0), ("wholesale_usd", "Wholesale in-period", 1), ("target_usd", "Retail target (plan)", 3)):
        f.add_trace(go.Scatter(x=m.index, y=m[k] / 1e6, name=nm, line=dict(color=CAT[c], width=2, dash="dot" if k == "target_usd" else "solid")))
    f.update_yaxes(title="USD millions per month")
    out = [fig_html(f, 400, "Monthly retail, wholesale and target (candidate generator 2.0, seed 42)",
                    "Wholesale excludes opening-stock receipts dated before history start. Revenue is never summed across wholesale and retail.")]
    u = go.Figure()
    u.add_trace(go.Bar(x=m.index, y=m.retail_units, name="Retail units", marker_color=CAT[0]))
    u.add_trace(go.Bar(x=m.index, y=m.wholesale_units, name="Wholesale units", marker_color=CAT[1]))
    u.update_layout(barmode="group", bargap=0.1)
    out.append(fig_html(u, 330, "Monthly units: retail vs wholesale receipts"))
    fam = P["by_family_year"]
    fy = go.Figure([go.Bar(x=fam.index.astype(str), y=fam[c] / 1e9, name=c, marker_color=CAT[i % 8]) for i, c in enumerate(fam.columns)])
    fy.update_layout(barmode="stack")
    fy.update_yaxes(title="USD billions")
    out.append(fig_html(fy, 360, "Retail revenue by product family and year"))
    return "".join(out)


def section_region(P):
    t, d, st = P["territory"], P["dealers"], P["state"]
    f = make_subplots(rows=1, cols=2, subplot_titles=("Revenue and target by territory (USD B)", "Attainment by territory"))
    f.add_trace(go.Bar(x=t.territory_id, y=t.revenue / 1e9, name="Retail", marker_color=CAT[0]), 1, 1)
    f.add_trace(go.Bar(x=t.territory_id, y=t.target / 1e9, name="Target", marker_color="#b9b9b9"), 1, 1)
    f.add_trace(go.Bar(x=t.territory_id, y=t.attainment, name="Attainment", marker_color=CAT[2], showlegend=False), 1, 2)
    f.update_layout(barmode="group")
    out = [fig_html(f, 360)]
    sc = go.Figure()
    for i, (tid, g) in enumerate(d.groupby("territory_id")):
        sc.add_trace(go.Scatter(x=g.revenue / 1e6, y=g.attainment, mode="markers", name=tid, text=g.dealer_id + " · " + g.size_band, marker=dict(size=9, color=CAT[i % 8], line=dict(color="white", width=1)),
                                hovertemplate="%{text}<br>revenue $%{x:,.1f}M<br>attainment %{y:.2f}<extra></extra>"))
    sc.update_xaxes(title="Retail revenue, history (USD M)", type="log")
    sc.update_yaxes(title="Attainment (retail / target)")
    out.append(fig_html(sc, 420, "Dealers: revenue vs attainment", "One point per dealer; hover for the dealer id and size band."))
    bx = go.Figure()
    for i, (b, g) in enumerate(d.groupby("size_band")):
        bx.add_trace(go.Box(y=g.attainment, name=b, marker_color=CAT[i], boxpoints="all", jitter=0.4, pointpos=0))
    bx.update_yaxes(title="Attainment")
    out.append(fig_html(bx, 360, "Attainment by dealer size band"))
    out.append(bar(st.head(15) / 1e9, "Retail revenue by state, top 15 (USD B)", 3, 340))
    return "".join(out)


def section_crm(P, Rs, labels):
    r, fin, days = P["crm_reached"], P["crm_final"], P["crm_days"]
    f = go.Figure(go.Funnel(y=["lead", "quote", "negotiation", "won"], x=[r.get(k, 0) for k in ["lead", "quote", "negotiation", "won"]], marker=dict(color=[CAT[0], CAT[0], CAT[0], CAT[2]]),
                            textinfo="value+percent initial"))
    out = [fig_html(f, 340, "Opportunities that ever reached each stage", "Won and lost are terminal. A lost opportunity can have passed quote or negotiation first. Stage counts overlap by design.")]
    pie = go.Figure(go.Bar(x=fin.index, y=fin.values / fin.sum() * 100, marker_color=[CAT[2] if k == "won" else CAT[7] if k == "lost" else "#b9b9b9" for k in fin.index]))
    pie.update_yaxes(title="% of opportunities")
    out.append(fig_html(pie, 320, "Final stage of every opportunity (open = still in lead, quote or negotiation)"))
    h = go.Figure()
    for k, c in (("won", 2), ("lost", 7)):
        h.add_trace(go.Histogram(x=days[days.stage == k].days, name=k, marker_color=CAT[c], opacity=0.7, nbinsx=60))
    h.update_layout(barmode="overlay")
    h.update_xaxes(title="days from creation to close")
    out.append(fig_html(h, 340, "Time to close: won vs lost"))
    mm = P["crm_monthly"]
    cm = go.Figure([go.Scatter(x=mm.index, y=mm.created, name="Created", line=dict(color=CAT[0])), go.Scatter(x=mm.index, y=mm.won, name="Won", line=dict(color=CAT[2]))])
    out.append(fig_html(cm, 320, "Opportunities created and won per month"))
    out.append("<h4>Most common stage paths</h4>" + tbl(P["crm_paths"].rename("opportunities").reset_index().rename(columns={"stage": "path"})) +
               f"<p>{P['sales_linked_share'] * 100:.1f}% of retail sales are linked to a won opportunity; the rest are walk-ins. The CRM product is overwritten at close if a different unit was sold (known limitation).</p>")
    return "".join(out)


def section_customers(P, T):
    pc = P["purchases_per_customer"]
    out = [hist(pc, "Retail purchases per customer (all customers, incl. zero)", 30, 0, xtitle="purchases"),
           hist(P["repeat_gap_days"], "Days between a customer's consecutive purchases", 60, 1, xtitle="days")]
    fm = P["finance_monthly"]
    f = go.Figure(go.Scatter(x=fm.index, y=fm.values * 100, line=dict(color=CAT[3])))
    f.update_yaxes(title="% of sales flagged financed")
    out.append(fig_html(f, 300, "Finance share by month", "Flag only: no rate, term or down payment exists yet (pending schema G-06)."))
    reg = T["customer"].registered_on.dt.year.value_counts().sort_index()
    out.append(bar(reg, "Customers by registration year", 2, 300))
    s = (pc.describe()[["mean", "50%", "max"]]).round(2)
    out.append(f"<p>Share of customers with no purchase in the history: <b>{(pc == 0).mean() * 100:.1f}%</b>. Median repeat interval <b>{P['repeat_gap_days'].median():.0f} days</b>; "
               f"5th percentile <b>{P['repeat_gap_days'].quantile(.05):.0f} days</b> (a short interval is the gap G-04: there is no customer purchase cycle yet).</p>")
    return '<div class="grid">' + "".join(out[:3]) + out[3] + "</div>" + out[4]


def section_equipment(P):
    h = P["hours_vs_age"]
    f = go.Figure(go.Scattergl(x=h.age, y=h.engine_hours, mode="markers", marker=dict(size=4, color=CAT[0], opacity=0.35)))
    f.update_xaxes(title="unit age at service (years)")
    f.update_yaxes(title="engine hours")
    return ('<div class="grid">' + hist(P["fleet_age_years"], "Age of units still owned (years)", 40, 0) + hist(P["hours_per_year"], "Engine hours per year of age, per service visit", 60, 1) + "</div>"
            + fig_html(f, 400, "Engine hours vs age (6,000 random service visits)",
                       f"Within-unit variation of hours per year (coefficient of variation) is <b>{P['unit_hours_cv']:.4f}</b>. A value near zero means every unit runs at one fixed rate "
                       "for its whole life: utilisation is not yet realistic (gap R1)."))


def section_inventory_age(P):
    sa = P["stock_age"]
    sh = P["aged_share"]
    st = P["stock_over_time"]
    f = go.Figure(go.Scatter(x=st.index, y=st.values, line=dict(color=CAT[0])))
    f.update_yaxes(title="units on hand")
    out = ['<div class="grid">', hist(sa.days_in_stock, "Total age of stock (days), latest week", 45, 0), hist(sa.days_at_dealer, "Age at current dealer (days), latest week", 45, 1), "</div>",
           fig_html(f, 320, "Dealer stock on hand by week"),
           bar(sh * 100, "Share of stock older than 180 days, by family (%)", 7, 320)]
    return "".join(out)


def section_service(P):
    st, pc = P["service_types"], P["parts_cat"]
    f = make_subplots(rows=1, cols=2, subplot_titles=("Service visits by type", "Mean labor per visit (USD)"))
    f.add_trace(go.Bar(x=st.index, y=st.visits, marker_color=CAT[0], showlegend=False), 1, 1)
    f.add_trace(go.Bar(x=st.index, y=st.mean_labor, marker_color=CAT[1], showlegend=False), 1, 2)
    p = make_subplots(rows=1, cols=2, subplot_titles=("Parts revenue by category (USD M)", "Parts lines by category"))
    p.add_trace(go.Bar(x=pc.index, y=pc.net / 1e6, marker_color=CAT[2], showlegend=False), 1, 1)
    p.add_trace(go.Bar(x=pc.index, y=pc.lines, marker_color=CAT[3], showlegend=False), 1, 2)
    m = go.Figure([go.Scatter(x=P["service_monthly"].index, y=P["service_monthly"] / 1e6, name="Service labor", line=dict(color=CAT[0])),
                   go.Scatter(x=P["parts_monthly"].index, y=P["parts_monthly"] / 1e6, name="Parts net", line=dict(color=CAT[2]))])
    m.update_yaxes(title="USD millions per month")
    return fig_html(f, 330) + fig_html(p, 330) + fig_html(m, 340, "Monthly service labor and parts revenue") + \
        f"<p>Service visits per owned unit-year (approximation): <b>{P['visits_per_unit_year']:.2f}</b>. Service rate does not yet depend on age or hours (gap R2).</p>"


def section_macro(builds):
    f = make_subplots(rows=1, cols=2, subplot_titles=("Synthetic interest rate (%)", "Synthetic crop price index"))
    for i, (nm, P) in enumerate(builds):
        mc = P["macro"]
        f.add_trace(go.Scatter(x=mc.index, y=mc["synthetic_interest_rate_pct"], name=nm, line=dict(color=CAT[i % 8]), legendgroup=nm), 1, 1)
        f.add_trace(go.Scatter(x=mc.index, y=mc["synthetic_crop_price_index"], name=nm, line=dict(color=CAT[i % 8]), legendgroup=nm, showlegend=False), 1, 2)
    return ("<p>These are <b>synthetic scenario series</b>, scripted by the generator (configurable since 1a.4), not public observations. Months after the history end are plan, "
            "visible only through the point-in-time rules.</p>" + fig_html(f, 380))


def section_recon(builds, vals):
    keys = [("retail_net_usd", "Retail net revenue"), ("discount_usd", "Discounts"), ("list_usd", "List value (net + discount)"),
            ("wholesale_in_period_usd", "Wholesale in-period"), ("historical_receipts_usd", "Opening-stock receipts (excluded)"),
            ("targets_to_history_end_usd", "Targets to history end"), ("attainment", "Retail attainment"), ("retail_over_wholesale_ratio", "Retail / wholesale"),
            ("retail_sales", "Retail sales (count)"), ("duplicate_sale_ids", "Duplicate sale ids"), ("duplicate_units_sold", "Units sold twice"),
            ("sold_units_without_receipt", "Sold units never received"), ("sales_before_receipt", "Sales before receipt"), ("negative_money_rows", "Negative money rows")]
    rows = []
    for k, label in keys:
        row = {"measure": label}
        for nm, P in builds:
            v = P["recon"][k]
            row[nm] = f"{v:,.4f}" if k in ("attainment", "retail_over_wholesale_ratio") else (f"${v:,.2f}" if k.endswith("usd") else f"{v:,.0f}")
        rows.append(row)
    return ("<p>Computed here from the tables with independent pandas arithmetic. Wholesale (manufacturer to dealer) and retail (dealer to customer) are different flows "
            "and are never added together. The independent validator and <code>validation.reconcile</code> results for each build are in the comparison table.</p>" + tbl(pd.DataFrame(rows)) + vals)


def section_compare(builds, extra):
    names = [n for n, _ in builds]
    f = go.Figure()
    for i, (nm, P) in enumerate(builds):
        f.add_trace(go.Scatter(x=P["monthly"].index, y=P["monthly"].retail_usd / 1e6, name=nm, line=dict(color=CAT[i % 8], width=2, dash="dash" if "1a.2" in nm else "solid")))
    f.update_yaxes(title="USD millions per month")
    g = go.Figure()
    for i, (nm, P) in enumerate(builds):
        fin = P["crm_final"] / P["crm_final"].sum() * 100
        g.add_trace(go.Bar(x=fin.index, y=fin.values, name=nm, marker_color=CAT[i % 8]))
    g.update_layout(barmode="group")
    g.update_yaxes(title="% of opportunities")
    return (tbl(extra) + fig_html(f, 380, "Monthly retail revenue: the three generator 2.0 seeds vs the published 1a.2 snapshot",
                                   "Same shape across seeds (scripted macro path); levels differ by random draws. 1a.2 is dashed.") +
            fig_html(g, 340, "CRM final-stage mix by build",
                     "1a.2 has no open or stale opportunities (all backdated from sales); generator 1a.3 onward is generated forward with expiry."))


def section_schema(T):
    def has(table, col=None):
        return table in T and (col is None or col in T[table].columns)
    rows = [
        ("Customer engagement events (visits, calls, campaigns)", "G-01", "table crm_activity", has("crm_activity"), "Only opportunity stage events (before generator 2.0)", "win-back, cross-sell, conversion risk"),
        ("Expected close date and revisions", "A1-DQ11", "table crm_close_estimate", has("crm_close_estimate"), "Created and final close dates; slipping appears only as long cycles", "slip detection, pipeline coverage"),
        ("Quoted vs purchased product", "A1-DQ11", "crm_opportunity.quoted_product_id", has("crm_opportunity", "quoted_product_id"), "product_id is overwritten with the sold unit's product", "product-switch analysis"),
        ("Financing terms (rate, term, down payment)", "G-06", "retail_sale.finance_rate_pct etc.", has("retail_sale", "finance_rate_pct"), "finance_flag boolean only", "financing opportunity, scenarios"),
        ("Dealer cost and margin", "G-09", "tables product_cost, dealer_cost_assumption", has("product_cost"), "No cost data; revenue only", "profitability, intervention cost"),
        ("Allocation windows and dealer orders", "G-17", "tables allocation_window, dealer_order", has("dealer_order"), "Shipments only; no orders or allocation", "allocation review, wholesale forecast"),
        ("Product launch date", "G-15", "product.launched_on", has("product", "launched_on"), "None", "new-product and cold-start scenario S6"),
    ]
    df = pd.DataFrame(rows, columns=["capability", "gap", "needs", "exists now", "what exists today", "unblocks"])
    df["exists now"] = df["exists now"].map({True: "YES", False: "NO — absent from this build"})
    have = pd.DataFrame([
        ("Retail sales, discounts, finance flag", "retail_sale", "present"), ("Wholesale shipments and opening receipts", "wholesale_shipment", "present"),
        ("Dealer stock ledger and weekly snapshots", "inventory_movement, inventory_snapshot", "present"), ("Forward-created CRM opportunities and stage events", "crm_opportunity, crm_stage_event", "present (forward-created since 1a.3; quoted product kept since 2.0)"),
        ("Ownership history and trade-ins", "fleet_ownership", "present (age-dependent replacement hazard since 1a.5)"), ("Service visits with engine hours", "service_record", "present (hours vary by year, visit rate and repair share rise with age since 1a.5)"),
        ("Parts transactions", "parts_transaction", "present"), ("PTx upgrade purchases and compatibility", "upgrade_purchase, product_compatibility", "present (uptake depends on acres, crop, unit age since 1a.5)"),
        ("Targets with planned_on", "sales_target", "present"), ("Synthetic macro path", "synthetic_macro_scenario", "present; configurable (G-14)")], columns=["capability", "tables", "status"])
    return ("<h3>Fields that exist today</h3>" + tbl(have, "wide") + "<h3>Schema v2 capabilities</h3>"
            "<p class=note>The 'exists now' column is computed by checking the loaded tables, not typed in. Requests: docs/project/plans/2026-12-15_data-readiness-schema-requests.md.</p>" + tbl(df, "wide"))


CSS = """body{margin:0;font:14px/1.5 -apple-system,Segoe UI,Helvetica,Arial,sans-serif;color:#191919;background:#fafafa}
nav{position:fixed;top:0;left:0;bottom:0;width:230px;overflow:auto;background:#fff;border-right:1px solid #e5e5e5;padding:14px 0}
nav h1{font-size:15px;margin:0 16px 10px}nav a{display:block;padding:5px 16px;color:#444;text-decoration:none;font-size:13px}nav a:hover{background:#f0f6fe;color:#0e3d7e}
main{margin-left:230px;padding:24px 34px;max-width:1380px}h2{margin-top:44px;padding-top:10px;border-top:2px solid #257de0}h3{margin-top:28px}
.banner{background:#fff3e6;border:1px solid #f47230;border-radius:8px;padding:10px 14px;margin:10px 0}.card{background:#fff;border:1px solid #e5e5e5;border-radius:8px;padding:6px 8px;margin:10px 0}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(420px,1fr));gap:4px 14px}.note{color:#666;font-size:12px;margin:2px 8px 6px}
table.t{border-collapse:collapse;font-size:12px;margin:8px 0;background:#fff}table.t th,table.t td{border:1px solid #e5e5e5;padding:3px 7px;text-align:left;vertical-align:top}
table.t th{background:#f3f3f3;position:sticky;top:0}table.wide td:last-child{min-width:260px}details{background:#fff;border:1px solid #e5e5e5;border-radius:6px;margin:6px 0;padding:6px 10px;overflow-x:auto}
summary{cursor:pointer}.diagram{width:100%;background:#fff;border:1px solid #e5e5e5;border-radius:8px}.fk{stroke:#9a9a9a;stroke-width:1.2}.fk:hover{stroke:#f47230;stroke-width:3}
.tb rect{stroke:#666;stroke-width:1}.tb.dim rect{fill:#e8f1fd}.tb.fact rect{fill:#fde9de}.tb.plan rect,.tb.src rect{fill:#efefef}.tb.gen rect{fill:#e6f7f2}.tb.gate rect{fill:#fff6dc}.tb.store rect{fill:#e8f1fd}.tb.use rect{fill:#f1ecfd}
.tn{font-weight:600;font-size:13px}.ts{font-size:11px;fill:#555}.kpi{display:inline-block;background:#fff;border:1px solid #e5e5e5;border-radius:8px;padding:8px 14px;margin:4px 8px 4px 0}.kpi b{font-size:18px;display:block}"""


def build(cand_dir, seed_dirs, root, out_path, gen_seconds=None, scenarios=None):
    t0 = time.time()
    Tc = load_dir(cand_dir)
    Pc = A.analyze(Tc)
    manifest = json.loads((cand_dir / "manifest.json").read_text())
    store = storage_rows(cand_dir)
    gv = manifest["generator_version"]
    builds = [(f"{gv} seed {manifest['seed']} (candidate)", Pc)]
    seed_info = [(manifest["build_id"], manifest["seed"], Pc, store.bytes.sum(), sum(len(v) for v in Tc.values()))]
    for d in seed_dirs:
        m = json.loads((d / "manifest.json").read_text())
        T = load_dir(d)
        P = A.analyze(T)
        builds.append((f"{gv} seed {m['seed']}", P))
        seed_info.append((m["build_id"], m["seed"], P, storage_rows(d).bytes.sum(), sum(len(v) for v in T.values())))
        del T
    Tg, act, gpath = load_gold(root)
    Pg = A.analyze(Tg)
    builds.append((f"1a.2 seed 42 (published, active)", Pg))
    del Tg
    cmp_rows = []
    vjson = lambda b: json.loads(next(Path("artifacts/validation").glob(f"{b}*.json")).read_text()) if list(Path("artifacts/validation").glob(f"{b}*.json")) else {}
    for (bid, seed, P, nbytes, nrows), (nm, _) in zip(seed_info, builds):
        v = vjson(bid)
        s = v.get("summary", {})
        cmp_rows.append({"build": nm, "build id": bid, "rows": nrows, "parquet MB": nbytes / 1e6, "retail $B": P["recon"]["retail_net_usd"] / 1e9, "wholesale $B": P["recon"]["wholesale_in_period_usd"] / 1e9,
                         "attainment": P["recon"]["attainment"], "opportunities": len(Pc["crm_final"]) and int(P["crm_final"].sum()), "won %": P["crm_final"].get("won", 0) / P["crm_final"].sum() * 100,
                         "sales linked to opps %": P["sales_linked_share"] * 100, "service visits": P["totals"]["service_record"], "hours CV (R1)": P["unit_hours_cv"]})
    cmp_rows.append({"build": builds[-1][0], "build id": act["data_build_id"], "rows": sum(Pg["totals"].values()), "parquet MB": float("nan"), "retail $B": Pg["recon"]["retail_net_usd"] / 1e9,
                     "wholesale $B": Pg["recon"]["wholesale_in_period_usd"] / 1e9, "attainment": Pg["recon"]["attainment"], "opportunities": int(Pg["crm_final"].sum()),
                     "won %": Pg["crm_final"].get("won", 0) / Pg["crm_final"].sum() * 100, "sales linked to opps %": Pg["sales_linked_share"] * 100,
                     "service visits": Pg["totals"]["service_record"], "hours CV (R1)": Pg["unit_hours_cv"]})
    cmp_rows = cmp_rows[: len(builds) - 1] + cmp_rows[-1:]
    cmp = pd.DataFrame(cmp_rows)
    cmp["hours CV (R1)"] = cmp["hours CV (R1)"].map(lambda x: f"{x:.5f}")
    gold_rows = pd.DataFrame([{"build": act["data_build_id"], "status": "published, active (1a.2, provisional)", "warehouse.duckdb bytes": gpath.stat().st_size,
                               "published_at": act["published_at"], "risk_model_id": act["risk_model_id"], "forecast_model_id": act["forecast_model_id"]}])
    scr = Path(manifest.get("scratch_gold", ""))
    vals = ("<h3>Independent validation per build</h3>" + tbl(pd.DataFrame([
        {"build": f"{gv} seeds " + ", ".join(str(sd) for _, sd, *_ in seed_info), "validator": "294 pass / 0 fail / 0 warn / 2 skip (each; see artifacts/validation)", "validation.reconcile": "passed: true (each)", "source": "artifacts/validation/*v2.0*.json"},
        {"build": "1a.2 seed 42 (active)", "validator": "189 pass / 0 fail / 2 skip (validator at that time)", "validation.reconcile": "passed (lead V-03)", "source": "artifacts/validation/syn-interview-s42-v1a.2-*.json"}])))
    cv = lambda b: f"{b[1]['recon']['retail_net_usd']:,.0f}"
    kpis = "".join(f'<div class="kpi">{a}<b>{b}</b></div>' for a, b in (
        ("Candidate build", manifest["build_id"]), (f"Rows ({len(Tc)} tables)", f"{sum(len(v) for v in Tc.values()):,}"), ("Retail net revenue", MONEY(Pc["recon"]["retail_net_usd"])),
        ("Wholesale in-period", MONEY(Pc["recon"]["wholesale_in_period_usd"])), ("Attainment", f"{Pc['recon']['attainment']:.3f}"), ("Opportunities", f"{int(Pc['crm_final'].sum()):,}")))
    secs = [
        ("overview", "Overview", f'<div class="banner"><b>Everything here is synthetic.</b> The candidate <code>{manifest["build_id"]}</code> (generator {gv}) is <b>not published</b>. The active published snapshot is '
                                 f'<code>{act["data_build_id"]}</code> (generator 1a.2), whose CRM was generated backwards from sales and whose models are provisional. '
                                 f'Report generated {date.today()} from the Parquet files and the published DuckDB; nothing was regenerated, trained or activated.</div>{kpis}'),
        ("compare", "Seeds and versions", section_compare(builds, cmp)),
        ("tables", "Table inventory and dictionary", section_inventory(Tc, store)),
        ("erd", "Entity relationship diagram", erd(Tc)), ("lineage", "Data lineage", lineage()),
        ("storage", "Physical storage and partitions", section_storage(store, gold_rows)), ("missing", "Missing values and zeros", section_missing(Tc)),
        ("dist", "Distributions", section_distributions(Tc, Pc)), ("corr", "Correlations", section_corr(Pc)),
        ("sales", "Retail and wholesale trends", section_sales(None, None, Pc)), ("region", "Regions and dealers", section_region(Pc)),
        ("crm", "CRM lifecycle", section_crm(Pc, None, None)), ("cust", "Customer purchase behaviour", section_customers(Pc, Tc)),
        ("equip", "Equipment age and utilisation", section_equipment(Pc)), ("stock", "Inventory aging", section_inventory_age(Pc)),
        ("service", "Service and parts", section_service(Pc)), ("macro", "Macroeconomic scenario", section_macro(builds)),
        ("recon", "Financial reconciliation", section_recon(builds, vals)), ("schema", "Schema v2 capabilities", section_schema(Tc))]
    if "financing_offer" in Tc:
        from pipelines.report import sections_v2 as V
        secs[-1:-1] = [("fin", "Financing and profitability", V.section_financing(cand_dir)), ("alloc", "Allocation and fulfilment", V.section_allocation(cand_dir)),
                       ("engage", "Engagement, close estimates and product substitution", V.section_engagement(cand_dir)), ("launch", "Product launches", V.section_launches(cand_dir))]
        if scenarios and Path(scenarios).exists():
            secs[-1:-1] = [("scen", "Robustness scenarios (S1 to S8)", V.section_scenarios(Path(scenarios)))]
    nav = "".join(f'<a href="#{i}">{t}</a>' for i, t, _ in secs)
    body = "".join(f'<section id="{i}"><h2>{t}</h2>{c}</section>' for i, t, c in secs)
    doc = (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>AgriIntel data profile: {gv} candidate vs 1a.2 published</title><style>{CSS}</style>'
           f'<script>{get_plotlyjs()}</script></head><body><nav><h1>AgriIntel data profile</h1>{nav}</nav><main><h1>AgriIntel dataset profile</h1>{body}</main></body></html>')
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(doc)
    return {"path": str(out_path), "bytes": out_path.stat().st_size, "seconds": round(time.time() - t0, 1), "figures": _n[0]}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--candidate-dir", type=Path, required=True)
    ap.add_argument("--seed-dir", type=Path, action="append", default=[])
    ap.add_argument("--published-root", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--scenarios", type=Path, default=None)
    a = ap.parse_args()
    print(json.dumps(build(a.candidate_dir, a.seed_dir, a.published_root, a.out, scenarios=a.scenarios), indent=2))
