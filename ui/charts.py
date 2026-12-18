"""C8 chart engine: render(ChartSpec, ToolResult) -> plotly Figure.

Plots only what the ToolResult holds. Validates before drawing and raises ChartError, so the caller can show
`table_fallback` instead. Missing values stay gaps; forecast columns are dashed and labelled; every figure carries
the data build and the evidence IDs it was drawn from.
"""
import pandas as pd
import plotly.graph_objects as go

from contracts.models import ChartSpec, Column, ToolResult
from ui.theme import GREY, PALETTE, RED, chart_theme


class ChartError(ValueError):
    """The spec and the result cannot be drawn honestly together."""


def _check(spec: ChartSpec, result: ToolResult, expected_build_id: str | None) -> dict[str, Column]:
    if result.error:
        raise ChartError(f"tool result carries an error: {result.error}")
    if expected_build_id and result.data_build_id != expected_build_id:
        raise ChartError(f"result is from build {result.data_build_id}, expected {expected_build_id}")
    cols = {c.name: c for c in result.columns}
    for name in [spec.x, *spec.y, *([spec.series] if spec.series else [])]:
        if name not in cols:
            raise ChartError(f"column '{name}' is not in the result (has {sorted(cols)})")
    for name in spec.y:
        if cols[name].type not in ("number", "integer"):
            raise ChartError(f"column '{name}' is {cols[name].type}, not a measure")
    if not spec.y:
        raise ChartError("at least one measure is required")
    for col in spec.y:
        if ("forecast" in col or col.startswith("projected_")) and col not in spec.forecast_columns:
            raise ChartError("forecast measures must be marked")
        if col in spec.forecast_columns and (col.startswith(("actual", "realized")) or _is_plan(col)):
            raise ChartError("observations and plans cannot be marked as forecasts")
    stray = [c for c in spec.forecast_columns if c not in spec.y]
    if stray:
        raise ChartError(f"forecast columns {stray} are not plotted")
    units = {cols[n].unit for n in spec.y}
    if len(units) > 1:
        raise ChartError(f"y columns mix units {sorted(map(str, units))} on one axis")
    return cols


def _is_plan(name: str) -> bool:
    return "target" in name


def _label(name: str, cols: dict[str, Column], forecast: bool) -> str:
    return name.removesuffix("_usd").replace("_", " ") + (" (forecast)" if forecast else " (plan)" if _is_plan(name) else "")


def _note(fig: go.Figure, text: str, y: float) -> None:
    fig.add_annotation(text=text, xref="paper", yref="paper", x=0, y=y, showarrow=False, align="left",
                       xanchor="left", yanchor="top", font={"size": 11, "color": GREY})


def render(spec: ChartSpec, result: ToolResult, expected_build_id: str | None = None, *, total: float | None = None) -> go.Figure:
    cols = _check(spec, result, expected_build_id)
    kind = spec.chart_type
    if kind in ("heatmap", "shap", "waterfall", "funnel", "before_after"):
        from ui import charts_extra as extra

        if len(spec.y) != 1 or bool(spec.series) != (kind == "heatmap"):
            raise ChartError("Invalid measure or grouping for this chart")
        y = spec.y[0]
        args = (result, spec.x, y, spec.title)
        if kind == "heatmap":
            fig = extra.render_heatmap(result, spec.x, spec.series, y, spec.title)
        elif kind == "funnel":
            fig = extra.render_funnel(*args)
        elif kind == "before_after":
            if len(result.rows) != 2 or len({r[spec.x] for r in result.rows}) != 2:
                raise ChartError("Expected two distinct phases")
            fig = extra.render_before_after(*args)
        else:
            if kind == "shap" and any(r[spec.x] in ("(base value)", "(margin)") for r in result.rows):
                raise ChartError("Exclude totals from the feature chart")
            fig = extra.render_contributions(*args, kind=kind, total=total, tol=0.011)
        if kind in ("before_after", "waterfall", "funnel"):
            axis = fig.update_xaxes if kind == "funnel" else fig.update_yaxes
            axis(title=cols[y].unit or y, tickprefix="$" if cols[y].unit == "USD" else "")
        fig.layout.meta = {**fig.layout.meta, "spec": spec.model_dump(), "result_ref": spec.result_ref}
        return fig
    fig = chart_theme(go.Figure())
    fig.update_layout(title=dict(text=spec.title, font_size=15, x=0.03), hovermode="x unified" if spec.chart_type == "line" else "closest",

                      meta={"spec": spec.model_dump(), "data_build_id": result.data_build_id, "result_ref": spec.result_ref,
                            "evidence_ids": [e.evidence_id for e in result.evidence]})
    _note(fig, f"Synthetic data · independent prototype<br>Build {result.data_build_id}", -0.24)
    if not result.rows:
        _note(fig, "No data for this scope.", 0.55)
        fig.update_xaxes(visible=False)
        fig.update_yaxes(visible=False)
        return fig

    df = pd.DataFrame(result.rows, columns=[c.name for c in result.columns])
    unit = cols[spec.y[0]].unit
    fig.update_xaxes(automargin=True, showgrid=False)
    fig.update_yaxes(title=spec.y[0].replace("_", " ") if len(spec.y) == 1 else (unit or ""))
    if unit and len(spec.y) == 1:
        fig.update_yaxes(title=f"{fig.layout.yaxis.title.text} ({unit})".strip())

    if unit in ("ratio", "probability"):
        fig.update_yaxes(tickformat=".0%")
    elif unit == "USD":
        fig.update_yaxes(tickprefix="$", tickformat=".3~s")
    groups = [(None, df)] if not spec.series else list(df.groupby(spec.series, sort=False, dropna=False))
    if spec.chart_type == "bar":
        groups = [(k, g.sort_values(spec.y[0], ascending=spec.y[0] == "retail_attainment", na_position="last")) for k, g in groups]
    elif spec.chart_type == "line":
        groups = [(k, g.sort_values(spec.x, kind="stable")) for k, g in groups]
    n = 0
    for key, g in groups:
        for col in spec.y:
            forecast = col in spec.forecast_columns
            name = _label(col, cols, forecast)
            if key is not None:
                group = "Unspecified" if pd.isna(key) else str(key)
                name = group if len(spec.y) == 1 and not forecast and not _is_plan(col) else f"{group} · {_label(col, cols, forecast)}"
            colour = RED if forecast else PALETTE[n % len(PALETTE)]
            n += 1
            ys = [None if pd.isna(v) else float(v) for v in g[col]]
            xs = list(g[spec.x])
            precision = ".1%" if unit in ("ratio", "probability") else ",.0f" if cols[col].type == "integer" else ",.2f"
            suffix = "" if precision == ".1%" else (unit or "")
            hover = f"{name}<br>%{{x}} · %{{y:{precision}}} {suffix}<extra></extra>"
            if spec.chart_type == "scatter" and {"dealer_id", "product_family"} <= set(g.columns):
                hover = "%{text}<br>" + hover
            if spec.chart_type == "line":
                fig.add_trace(go.Scatter(x=xs, y=ys, name=name, mode="lines+markers", connectgaps=False,
                                         line={"color": colour, "width": 2, "dash": "dash" if forecast else "dot" if _is_plan(col) else "solid"},
                                         hovertemplate=hover))
            elif spec.chart_type == "scatter":
                fig.add_trace(go.Scatter(x=xs, y=ys, name=name, mode="markers",
                                         text=(g.dealer_id + " · " + g.product_family).tolist() if {"dealer_id", "product_family"} <= set(g.columns) else None, marker={"color": colour},
                                         hovertemplate=hover))
            else:
                fig.add_trace(go.Bar(x=xs, y=ys, name=name, marker={"color": colour,
                                                                       "pattern": {"shape": "/" if forecast else ""}},
                                     hovertemplate=hover))
    return fig


def table_fallback(result: ToolResult) -> pd.DataFrame:
    """Rows with units in the headers, shown when a chart cannot be drawn."""
    names = {c.name: f"{c.name} ({c.unit})" if c.unit else c.name for c in result.columns}
    return pd.DataFrame(result.rows, columns=[c.name for c in result.columns]).rename(columns=names)
