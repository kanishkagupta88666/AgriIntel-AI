"""Presentation adapters for the eight existing Python Plotly renderers."""

import json
from pathlib import Path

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


def pack(fig):
    fig.update_layout(
        template=None,
        height=None,
        autosize=True,
        font={
            "family": "Inter Variable, sans-serif",
            "size": 11,
            "color": PALETTE["muted-foreground"],
        },
        margin={"l": 48, "r": 15, "t": 66, "b": 38},
        title_font_size=13,
        legend={"orientation": "h", "x": 0, "y": 1.01, "font_size": 11},
    )
    fig.update_yaxes(gridcolor=PALETTE["chart-grid"])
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


# The first ten rows retain service selection, without aggregating customer scores.
VIEWS = {
    "risk": (
        "risks",
        "dealer_id",
        "projected_shortfall_usd",
        "Projected shortfall · USD",
        True,
    ),
    "probability": (
        "risks",
        "dealer_id",
        "risk_probability",
        "Estimated miss probability",
        True,
    ),
    "parts": (
        "growth",
        "customer_id",
        "expected_value_usd",
        "Gross parts potential · USD",
        True,
    ),
    "history": (
        "historical",
        "customer_id",
        "value_36m_usd",
        "Historical spend · 36 months · USD",
        False,
    ),
    "quotes": (
        "conversion",
        "opportunity_id",
        "quoted_value_usd",
        "Quoted amount · USD",
        False,
    ),
    "territories": (
        "market",
        "territory_id",
        "retail_usd_12m",
        "Retail · trailing 12 months · USD",
        False,
    ),
    "units": (
        "market",
        "territory_id",
        "retail_units_12m",
        "Retail · trailing 12 months · units",
        False,
    ),
}


def service_charts(feeds):
    for key, (source, category, measure, title, estimate) in VIEWS.items():
        result = feeds.get(source)
        if not result:
            continue
        rows = [
            r
            for r in result.rows[:10]
            if r.get(category) and r.get(measure) is not None
        ]
        if not rows or len({r[category] for r in rows}) != len(rows):
            continue
        spec = ChartSpec(
            chart_type="bar",
            title=title,
            result_ref=source,
            x=category,
            y=[measure],
            forecast_columns=[measure] if estimate else [],
        )
        figure = render(
            spec, result.model_copy(update={"rows": rows}), result.data_build_id
        )
        figure.update_yaxes(title="", automargin=True)
        figure.update_xaxes(
            type="category",
            categoryorder="array",
            categoryarray=[r[category] for r in rows],
        )
        yield key, pack(figure)


def build_charts(feeds, scope):
    figures = dict(service_charts(feeds))
    sales = feeds["sales"]
    for name, cols in [
        ("Retail", ["retail_revenue_usd", "target_retail_usd"]),
        ("Wholesale", ["wholesale_revenue_usd"]),
    ]:
        fig = chart(sales, "line", name + " · USD", "period_start", cols)
        fig.update_layout(title_text="", margin_t=40, showlegend=True)
        fig.update_xaxes(
            type="date",
            tickformat="%b %y",
            dtick="M1" if len(sales.rows) <= 6 else "M3",
            tick0=scope.period_start,
        )
        for trace, label, color in zip(
            fig.data, [name, "Target"], [PALETTE["observed"], PALETTE["primary"]]
        ):
            trace.update(name=label, line_color=color, line_width=2.6, marker_size=7)
        if fig.data:
            fig.data[0].update(fill="tozeroy", fillcolor="rgba(21,108,100,.06)")
        figures[name] = pack(fig)
        figures[name]["layout"]["margin"]["t"] = 38

    dealers = feeds["dealers"]
    ranked = sorted(
        (r for r in dealers.rows if r["realized_gap_usd"] is not None),
        key=lambda r: r["realized_gap_usd"],
        reverse=True,
    )
    figures["gaps"] = pack(
        chart(
            dealers.model_copy(update={"rows": ranked[:12]}),
            "bar",
            "Realized gap · USD",
            "dealer_id",
            ["realized_gap_usd"],
        )
    )
    heat = render_heatmap(
        dealers, "territory_id", "dealer_id", "retail_attainment", "Retail attainment"
    )
    heat.update_traces(
        reversescale=True,
        colorbar={"tickformat": ".0%", "title": "Plan"},
        hovertemplate="%{y} · %{x}<br>%{z:.1%} of target<extra></extra>",
    )
    figures["map"] = pack(heat)
    if inv := feeds.get("inventory"):
        figures["stock"] = pack(
            chart(
                inv,
                "scatter",
                "Stock age vs units sold",
                "avg_days_in_stock",
                ["units_sold_trailing_3m"],
            )
        )
        figures["aging"] = pack(
            render_heatmap(
                inv, "product_family", "dealer_id", "aged_units", "Aged units"
            )
        )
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
