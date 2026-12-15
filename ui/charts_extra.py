"""The other chart types of README section 15, drawn from a ToolResult with the same rules as ui/charts.py.

`ChartSpec.chart_type` (contracts/models.py, lead-owned) only allows line, bar and scatter, so these take explicit column
names instead. Contract change requested: add heatmap, funnel, shap, waterfall and before_after to `ChartSpec.chart_type`.
"""
import plotly.graph_objects as go

from contracts.models import ToolResult
from ui.charts import ChartError, _note
from ui.theme import CHARCOAL, GREY, RED


def _frame(title: str, result: ToolResult, *cols: str) -> go.Figure:
    if result.error:
        raise ChartError(f"tool result carries an error: {result.error}")
    have = {c.name: c for c in result.columns}
    for c in cols:
        if c not in have:
            raise ChartError(f"column '{c}' is not in the result (has {sorted(have)})")
    fig = go.Figure()
    fig.update_layout(title=title, template="plotly_white", margin={"b": 90},
                      meta={"data_build_id": result.data_build_id, "evidence_ids": [e.evidence_id for e in result.evidence]})
    _note(fig, f"Data build {result.data_build_id}. Synthetic data; independent prototype.", -0.18)
    if not result.rows:
        _note(fig, "No data for this scope.", 0.55)
    return fig


def _num(result, col):
    if {c.name: c.type for c in result.columns}[col] not in ("number", "integer"):
        raise ChartError(f"column '{col}' is not a measure")


def render_heatmap(result: ToolResult, x: str, y: str, z: str, title: str) -> go.Figure:
    """Cells are z by (x, y); a missing cell stays blank, never zero."""
    fig = _frame(title, result, x, y, z)
    _num(result, z)
    if not result.rows:
        return fig
    xs = list(dict.fromkeys(r[x] for r in result.rows))
    ys = list(dict.fromkeys(r[y] for r in result.rows))
    cell = {(r[x], r[y]): r[z] for r in result.rows}
    if len(cell) != len(result.rows):
        raise ChartError("duplicate heatmap cell")
    fig.add_trace(go.Heatmap(x=xs, y=ys, z=[[cell.get((a, b)) for a in xs] for b in ys], colorscale=[[0, "#F2F2F2"], [1, RED]],
                             hoverongaps=False, colorbar={"title": next(c.unit or z for c in result.columns if c.name == z)}))
    return fig


def render_funnel(result: ToolResult, stage: str, value: str, title: str) -> go.Figure:
    """Stages in the given row order; values must not increase down the funnel."""
    fig = _frame(title, result, stage, value)
    _num(result, value)
    vals = [r[value] for r in result.rows]
    if any(v is None or v < 0 for v in vals) or any(b > a for a, b in zip(vals, vals[1:])):
        raise ChartError("funnel values must be present and non-increasing")
    if result.rows:
        fig.add_trace(go.Funnel(y=[r[stage] for r in result.rows], x=vals, marker={"color": CHARCOAL}))
    return fig


def render_contributions(result: ToolResult, label: str, value: str, title: str, *, kind: str = "shap",
                         total: float | None = None, tol: float = 1e-6) -> go.Figure:
    """SHAP: signed bars sorted by size. Waterfall: needs the total, and the parts must add up to it (no invented decomposition)."""
    fig = _frame(title, result, label, value)
    _num(result, value)
    rows = [r for r in result.rows if r[value] is not None]
    if kind == "waterfall":
        if len(rows) != len(result.rows) or total is None or abs(sum(r[value] for r in rows) - total) > max(tol, abs(total) * 1e-9):
            raise ChartError("waterfall contributions do not add up to the stated total")
        if rows:
            fig.add_trace(go.Waterfall(x=[r[label] for r in rows] + ["total"], y=[r[value] for r in rows] + [0],
                                       measure=["relative"] * len(rows) + ["total"],
                                       increasing={"marker": {"color": CHARCOAL}}, decreasing={"marker": {"color": RED}}))
    elif kind == "shap":
        rows = sorted(rows, key=lambda r: abs(r[value]))
        if rows:
            fig.add_trace(go.Bar(y=[r[label] for r in rows], x=[r[value] for r in rows], orientation="h",
                                 marker={"color": [RED if r[value] > 0 else GREY for r in rows]}))
        fig.update_xaxes(title="contribution to the model margin (signed)")
    else:
        raise ChartError(f"unknown contribution chart '{kind}'")
    return fig


def render_before_after(result: ToolResult, phase: str, value: str, title: str, *, scenario: bool = True) -> go.Figure:
    """Two observations around an action. Labelled as a simulated before/after, not as proof of uplift."""
    fig = _frame(title, result, phase, value)
    _num(result, value)
    if result.rows:
        fig.add_trace(go.Scatter(x=[r[phase] for r in result.rows], y=[None if r[value] is None else float(r[value]) for r in result.rows],
                                 mode="lines+markers", connectgaps=False, line={"color": CHARCOAL}))
    _note(fig, "Simulated before/after observation; no comparison group, so not evidence of uplift." if scenario else "", -0.28)
    return fig
