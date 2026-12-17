"""Presentation adapters for the eight existing Python Plotly renderers."""

import json
from datetime import date
from pathlib import Path

import plotly.graph_objects as go

from contracts.models import ChartSpec, Column, ToolResult
from ui.charts import ChartError, render
from ui.charts_extra import (
    render_before_after,
    render_contributions,
    render_funnel,
    render_heatmap,
)
from ui.data import window as data_window
from ui.outlook import forecast_comparison, shortfall_bridge

PALETTE = json.loads((Path(__file__).parent / "src/palette.json").read_text())


CRM_ORDER = ("lead", "quote", "negotiation")


def stage_counts(rows):
    stages = [r for r in rows if r["metric"] == "open_opportunities"]
    if len(stages) != len(CRM_ORDER) or {r["stage"] for r in stages} != set(CRM_ORDER):
        return []
    return sorted(stages, key=lambda r: CRM_ORDER.index(r["stage"]))


TARGET_FILL = "#b3bcc8"  # light tint of the target slate, so bar and legend swatch match
ACTUAL, TARGET, FORECAST, GAP = (
    PALETTE["observed"],
    PALETTE["target"],
    PALETTE["forecast"],
    PALETTE["comparison"],
)


def pack(fig, *, money=None, unit=None, period=None, focus=None, note=None, labels=False):
    """Common presentation. `money` names the USD axis ("x" or "y") for the client's compact formatting.

    The plotted title stays as the business title (the client shows it in the panel header
    and removes it from the plot). Numbers are never altered.
    """
    fig.update_layout(
        template=None,
        height=None,
        autosize=True,
        font={
            "family": "Inter Variable, sans-serif",
            "size": 12,
            "color": PALETTE["muted-foreground"],
        },
        margin={"l": 56, "r": 14, "t": 30, "b": 44},
        title_font_size=13,
        showlegend=len([t for t in fig.data if t.showlegend is not False]) > 1,
        legend={
            "orientation": "h",
            "x": 0,
            "y": 1.04,
            "yanchor": "bottom",
            "font_size": 12,
        },
        hoverlabel={"font_size": 13},
        plot_bgcolor="white",
    )
    meta = dict(fig.layout.meta or {})
    meta.update(
        {
            k: v
            for k, v in (
                ("money", money),
                ("unit", unit),
                ("period", period),
                ("focus", focus),
                ("note", note),
                ("labels", labels),
            )
            if v
        }
    )
    fig.update_layout(meta=meta)
    fig.update_yaxes(gridcolor=PALETTE["chart-grid"], zeroline=False)
    # The shared container carries the build and prototype label below the plot.
    fig.layout.annotations = [
        a for a in fig.layout.annotations if not a.text.startswith("Synthetic")
    ]
    for trace in fig.data:
        if trace.type == "bar" and trace.marker.color == "#272727":
            trace.marker.color = PALETTE["comparison"]
    return json.loads(fig.to_json())


def chart(source, kind, title, x, y):
    spec = ChartSpec(chart_type=kind, title=title, result_ref="dashboard", x=x, y=y)
    return render(spec, source, source.data_build_id)


# Each view ranks every row of its feed by the measure, then shows the top few. The cut happens after
# sorting, so a feed's own rank order never decides what is shown. Feeds that the services cap at 20 rows
# are described as "among the listed", never as the largest overall.
# (source feed, label column, measure, title, forecast?, rows shown, feed is complete, focus kind)
VIEWS = {
    "risk": ("risks", "dealer_id", "projected_shortfall_usd", "Largest Projected Shortfalls", True, 8, True, "dealer"),
    "probability": ("risks", "dealer_id", "risk_probability", "Chance of Missing Target", True, 8, True, "dealer"),
    "parts": ("growth", "customer_id", "expected_value_usd", "Parts Revenue Potential", True, 10, False, None),
    "history": ("historical", "customer_id", "value_36m_usd", "Past Customer Spend", False, 10, False, None),
    "quotes": ("conversion", "opportunity_id", "quoted_value_usd", "Quoted Value", False, 10, False, None),
    "territories": ("market", "territory_id", "retail_usd_12m", "Retail Sales by Territory", False, 10, True, "territory"),
    "units": ("market", "territory_id", "retail_units_12m", "Units Sold by Territory", False, 10, True, "territory"),
}


def service_charts(feeds):
    for key, (source, category, measure, title, estimate, limit, complete, focus) in VIEWS.items():
        result = feeds.get(source)
        if not result:
            continue
        usable = [r for r in result.rows if r.get(category) and r.get(measure) is not None]
        if not usable or len({r[category] for r in usable}) != len(usable):
            continue
        usable.sort(key=lambda r: (-r[measure], str(r[category])))
        rows = usable[:limit]
        spec = ChartSpec(
            chart_type="bar",
            title=title,
            result_ref=source,
            x=category,
            y=[measure],
            forecast_columns=[measure] if estimate else [],
        )
        render(spec, result.model_copy(update={"rows": rows}), result.data_build_id)  # validates
        money = measure.endswith("_usd")
        ids = [r[category] for r in rows]
        marker = (
            {
                "color": "rgba(180,83,9,.16)",
                "pattern": {"shape": "/", "fgcolor": FORECAST, "size": 7},
                "line": {"color": FORECAST, "width": 1.2},
            }
            if estimate
            else {"color": ACTUAL}
        )
        fig = go.Figure(layout={"meta": {}})
        fig.add_bar(
            x=[r[measure] for r in rows],
            y=ids,
            orientation="h",
            name=title,
            marker=marker,
            customdata=[[i] for i in ids],
        )
        if not money:
            share = "probability" in measure
            fmt = ".1%" if share else ",.0f"
            fig.update_traces(
                texttemplate="%{x:" + fmt + "}",
                textposition="outside",
                cliponaxis=False,
                hovertemplate="<b>%{y}</b><br>%{x:" + fmt + "}<extra></extra>",
            )
            fig.update_xaxes(tickformat=".0%" if share else ",.0f")
        fig.update_layout(title_text=title, bargap=0.35, showlegend=False)
        fig.update_yaxes(
            type="category", categoryorder="array", categoryarray=ids, autorange="reversed", title="", automargin=True
        )
        fig.update_xaxes(title="", rangemode="tozero")
        if not money:
            fig.update_xaxes(range=[0, max(r[measure] for r in rows) * 1.2 or 1])
        _bar_style(fig, horizontal=True)
        noun = {"risks": "dealers", "market": "territories"}.get(source, "listed records")
        note = (
            f"Showing the top {len(rows)} of {len(usable)} {noun}, ranked by this measure."
            if complete and len(usable) > len(rows)
            else f"All {len(usable)} {noun}, ranked by this measure."
            if complete
            else f"Top {len(rows)} among the {len(usable)} listed. The list is capped, so this is not a ranking of everything."
        )
        yield key, pack(
            fig,
            money="x" if money else None,
            unit="US dollars" if money else "probability" if "probability" in measure else "units",
            focus=focus,
            note=note,
            labels=money,
        )


def _day(value):
    return value if isinstance(value, date) else date.fromisoformat(str(value)[:10])


def _span(first, last):
    """Two-line category label such as "Nov–Jan<br>2025–26"."""
    a, b = _day(first), _day(last)
    if (a.year, a.month) == (b.year, b.month):
        return f"{a:%b}<br>{a.year}"
    years = str(a.year) if a.year == b.year else f"{a.year}–{str(b.year)[2:]}"
    return f"{a:%b}–{b:%b}<br>{years}"


def _long(value):
    d = _day(value)
    return f"{d:%b} {d.day}, {d.year}"


def _bar_style(fig, *, horizontal=False):
    fig.update_traces(marker_line_width=0, selector={"type": "bar"})
    fig.update_xaxes(showgrid=horizontal, gridcolor=PALETTE["chart-grid"], fixedrange=True)
    fig.update_yaxes(showgrid=not horizontal, fixedrange=True)


def sales_chart(sales, name, scope):
    """Monthly line chart. Retail carries its plan as a dashed neutral line."""
    columns = ["retail_revenue_usd", "target_retail_usd"] if name == "Retail" else ["wholesale_revenue_usd"]
    fig = chart(sales, "line", "Sales vs. Target" if name == "Retail" else "Wholesale Sales", "period_start", columns)
    fig.update_layout(margin_t=30)
    fig.update_xaxes(
        type="date",
        tickformat="%b %Y",
        hoverformat="%B %Y",
        dtick="M1" if len(sales.rows) <= 6 else "M3",
        tick0=scope.period_start,
        showgrid=False,
        fixedrange=True,
        title="",
    )
    fig.update_yaxes(title="", rangemode="tozero", fixedrange=True)
    styles = [
        ("Actual sales" if name == "Retail" else "Wholesale shipments", ACTUAL, "solid"),
        ("Target", TARGET, "dash"),
    ]
    for trace, (label, color, dash) in zip(fig.data, styles):
        trace.update(name=label, line={"color": color, "width": 2.6, "dash": dash}, marker={"size": 7, "color": color})
    if fig.data:
        fig.data[0].update(fill="tozeroy", fillcolor="rgba(21,108,100,.07)")
    return pack(fig, money="y", unit="US dollars")


def region_rows(dealers):
    """Dealer rows summed by territory. Territories without any target keep a null target."""
    names = {}
    total = {}
    for r in dealers.rows:
        key = r["territory_id"]
        names.setdefault(key, r.get("territory_name") or key)
        slot = total.setdefault(key, {"revenue": 0.0, "target": None, "dealers": 0})
        slot["revenue"] += r["retail_revenue_usd"] or 0.0
        if r["target_retail_usd"] is not None:
            slot["target"] = (slot["target"] or 0.0) + r["target_retail_usd"]
        slot["dealers"] += 1
    rows = [
        {
            "id": key,
            "name": names[key],
            "revenue": round(v["revenue"], 2),
            "target": None if v["target"] is None else round(v["target"], 2),
            "attainment": (v["revenue"] / v["target"]) if v["target"] else None,
            "dealers": v["dealers"],
        }
        for key, v in total.items()
    ]
    return sorted(rows, key=lambda r: (-r["revenue"], r["id"]))


def regions_chart(dealers):
    rows = region_rows(dealers)
    if not rows:
        return None
    fig = go.Figure(layout={"meta": {}})
    labels = [r["name"] for r in rows]
    custom = [[r["id"], r["revenue"], r["target"], r["attainment"], r["dealers"]] for r in rows]
    fig.add_bar(x=labels, y=[r["revenue"] for r in rows], name="Actual sales", customdata=custom,
                marker_color=ACTUAL)
    fig.add_bar(x=labels, y=[r["target"] for r in rows], name="Target", customdata=custom,
                marker_color=TARGET_FILL)
    fig.update_layout(title_text="Regional Sales Performance", barmode="group", bargap=0.35,
                      bargroupgap=0.08, hovermode="x unified")
    fig.update_xaxes(type="category", categoryorder="array", categoryarray=labels, title="")
    fig.update_yaxes(title="", rangemode="tozero")
    _bar_style(fig)
    return pack(fig, money="y", unit="US dollars", focus="territory")


def gaps_chart(dealers, limit=8):
    below = sorted(
        (r for r in dealers.rows if (r["realized_gap_usd"] or 0) > 0),
        key=lambda r: (-r["realized_gap_usd"], r["dealer_id"]),
    )
    ranked = below[:limit]
    if not ranked:
        return None
    ids = [r["dealer_id"] for r in ranked]
    fig = go.Figure(layout={"meta": {}})
    fig.add_bar(
        x=[r["realized_gap_usd"] for r in ranked],
        y=ids,
        orientation="h",
        name="Gap to target",
        marker_color=GAP,
        customdata=[
            [r["dealer_id"], r["territory_id"], r["retail_revenue_usd"], r["target_retail_usd"], r["retail_attainment"]]
            for r in ranked
        ],
    )
    fig.update_layout(title_text="Dealers Below Target", bargap=0.35, showlegend=False)
    fig.update_yaxes(type="category", categoryorder="array", categoryarray=ids, autorange="reversed",
                     title="", automargin=True)
    fig.update_xaxes(title="", rangemode="tozero")
    _bar_style(fig, horizontal=True)
    return pack(
        fig,
        money="x",
        unit="US dollars",
        focus="dealer",
        labels=True,
        note=f"Top {len(ranked)} of {len(below)} dealers below target, by dollars short."
        if len(below) > len(ranked)
        else f"All {len(below)} dealers below target, by dollars short.",
    )


def outlook_chart(feeds, scope):
    """Equal three-month revenue totals: observed windows, then the sum of dealer point forecasts.

    Returns None whenever the sum would not be honest: a product family is selected, a feed is missing,
    or any dealer in scope has no forecast. No interval is drawn, because dealer intervals cannot be added.
    """
    history, risks, dealers = feeds.get("history"), feeds.get("risks"), feeds.get("dealers")
    if scope.product_family or not (history and risks and dealers and dealers.rows):
        return None
    months = [r for r in history.rows if r.get("is_complete") and r.get("retail_revenue_usd") is not None]
    months.sort(key=lambda r: str(r["period_start"]))
    months = months[len(months) % 3 :]
    forecast = {r["dealer_id"]: r for r in risks.rows if r.get("forecast_revenue_usd") is not None}
    if not months or any(r["dealer_id"] not in forecast for r in dealers.rows):
        return None
    used = [forecast[r["dealer_id"]] for r in dealers.rows]
    windows = {(r["window_start"], r["window_end"]) for r in used}
    if len(windows) != 1:
        return None
    start, end = next(iter(windows))
    past = [months[i : i + 3] for i in range(0, len(months), 3)]
    labels = [_span(w[0]["period_start"], w[-1]["period_end"]) for w in past]
    values = [round(sum(r["retail_revenue_usd"] for r in w), 2) for w in past]
    future = _span(start, end)
    total = round(sum(r["forecast_revenue_usd"] for r in used), 2)
    fig = go.Figure(layout={"meta": {}})
    fig.add_bar(x=labels + [future], y=values + [None], name="Actual sales", marker_color=ACTUAL)
    fig.add_bar(
        x=labels + [future],
        y=[None] * len(values) + [total],
        name="Forecast (provisional)",
        marker={"color": "rgba(180,83,9,.16)", "pattern": {"shape": "/", "fgcolor": FORECAST, "size": 7},
                "line": {"color": FORECAST, "width": 1.5}},
        meta={"suffix": f"Provisional · sum of {len(used)} dealer forecasts, no interval"},
    )
    fig.update_layout(title_text="Revenue Outlook", barmode="overlay", bargap=0.35, hovermode="x unified")
    fig.update_xaxes(type="category", categoryorder="array", categoryarray=labels + [future], title="")
    fig.update_yaxes(title="", rangemode="tozero")
    _bar_style(fig)
    return pack(
        fig,
        labels=True,
        money="y",
        unit="US dollars · three-month totals",
        period=f"{_long(past[0][0]['period_start'])} – {_long(past[-1][-1]['period_end'])}, "
        f"forecast {_long(start)} – {_long(end)}",
        note=f"Forecast adds the point forecasts of {len(used)} of {len(dealers.rows)} dealers in scope. Provisional.",
    )


def aging_chart(inv):
    """Aged units by product family. The feed has no age ranges, so none are drawn."""
    families = {}
    for r in inv.rows:
        slot = families.setdefault(r["product_family"], [0, 0])
        slot[0] += r["aged_units"] or 0
        slot[1] += r["units_on_hand"] or 0
    if not families:
        return None
    ordered = sorted(families.items(), key=lambda kv: (-kv[1][0], kv[0]))
    labels = [k.replace("_", " ").capitalize() for k, _ in ordered]
    fig = go.Figure(layout={"meta": {}})
    fig.add_bar(x=[v[0] for _, v in ordered], y=labels, orientation="h", name="Aged units",
                marker_color=GAP, customdata=[[k, v[1]] for k, v in ordered])
    fig.update_layout(title_text="Ageing Inventory", bargap=0.4, showlegend=False)
    fig.update_yaxes(type="category", categoryorder="array", categoryarray=labels,
                     autorange="reversed", title="", automargin=True)
    fig.update_xaxes(title="", range=[0, max(v[0] for _, v in ordered) * 1.15 or 1])
    fig.update_traces(texttemplate="%{x:,.0f}", textposition="outside", cliponaxis=False)
    _bar_style(fig, horizontal=True)
    return pack(fig, unit="units over 180 days in stock")


def build_charts(feeds, scope):
    figures = dict(service_charts(feeds))
    sales = feeds["sales"]
    for name in ("Retail", "Wholesale"):
        figures[name] = sales_chart(sales, name, scope)
    dealers = feeds["dealers"]
    for key, built in (
        ("gaps", gaps_chart(dealers)),
        ("regions", regions_chart(dealers)),
        ("outlook", outlook_chart(feeds, scope)),
        ("aging", aging_chart(feeds["inventory"]) if feeds.get("inventory") else None),
    ):
        if built:
            figures[key] = built
    if crm := feeds.get("crm"):
        stages = stage_counts(crm.rows)
        if stages:
            try:
                figures["funnel"] = pack(
                    render_funnel(
                        crm.model_copy(update={"rows": stages}),
                        "stage",
                        "value",
                        "Open counts by stage",
                    )
                )
            except ChartError:
                pass  # Non-monotone stage stocks stay in the table.
    if drivers := feeds.get("drivers"):
        visible = drivers.model_copy(
            update={"rows": [r for r in drivers.rows if r["rank"] is not None]}
        )
        figures["shap"] = pack(
            render_contributions(
                visible, "feature", "contribution_logodds", "Risk · log-odds"
            )
        )
    if detail := feeds.get("forecast"):
        for row in detail.rows:
            if (
                row["dealer_id"] != scope.dealer_id
                or row["forecast_revenue_usd"] is None
            ):
                continue
            if dealers.rows and (scope.period_start, scope.period_end) == data_window(
                scope.as_of_date
            ):
                figures["forecast"] = pack(forecast_comparison(detail, row, dealers))
            if bridge := shortfall_bridge(detail, row):
                figures["bridge"] = pack(bridge[1])
            break
    return figures


def outcome_chart(build, outcome):
    source = ToolResult(
        data_build_id=build,
        columns=[
            Column(name="phase", type="string"),
            Column(name="value", type="number", unit=outcome.unit),
        ],
        rows=[
            {"phase": "Before", "value": outcome.baseline_value},
            {"phase": "After", "value": outcome.follow_up_value},
        ],
    )
    return pack(
        render_before_after(
            source, "phase", "value", f"{outcome.metric} · {outcome.unit}"
        )
    )
