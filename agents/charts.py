"""Chart specifications, built only from structured results. A spec names columns; it never carries values.

ui.charts.render draws line, bar and scatter directly. For the other types the column roles are:
heatmap x, series (row category), y[0] (cell value); funnel x (stage), y[0]; shap x (feature), y[0];
waterfall x (component), y[0] (amounts that add up to the total); before_after x (phase), y[0].
"""
from contracts.models import ChartSpec, Column, ToolResult

_RANK_LABEL = {"risk_probability": "miss-risk probability", "projected_shortfall_usd": "projected shortfall (USD)"}


def rank_chart(res: ToolResult, key: str) -> ChartSpec:
    window = f"{res.rows[0]['window_start']} to {res.rows[0]['window_end']}" if res.rows else "next 3 months"
    return ChartSpec(chart_type="bar", result_ref="ranking" if key else "rank_risks", x="dealer_id",
                     y=[key or "projected_shortfall_usd"], forecast_columns=[key or "projected_shortfall_usd"],
                     title=f"{_RANK_LABEL[key or 'projected_shortfall_usd'].capitalize()}, {window} (provisional model "
                           "forecast, synthetic data)")


def tool_charts(tool: str, res: ToolResult) -> list[ChartSpec]:
    if not res.rows:
        return []
    if tool == "forecast_demand" and len({r["territory_id"] for r in res.rows}) == 1:
        return [ChartSpec(chart_type="line", result_ref=tool, x="month", y=["forecast_units"], series="product_family",
                          forecast_columns=["forecast_units"], title=f"Unit demand forecast, territory "
                          f"{res.rows[0]['territory_id']} (provisional, synthetic)")]
    if tool == "compare_dealers":
        return [ChartSpec(chart_type="bar", result_ref=tool, x="dealer_id", y=["attainment"],
                          title="Retail attainment by dealer, trailing 12 months (observed, synthetic)")]
    if tool == "simulate_scenario":
        return [ChartSpec(chart_type="bar", result_ref=tool, x="product_family",
                          y=["base_revenue_usd", "scenario_revenue_usd"],
                          forecast_columns=["base_revenue_usd", "scenario_revenue_usd"],
                          title="Base and scenario revenue by family, next 3 months (assumption-based, synthetic)")]
    if tool == "find_trade_candidates":
        return [ChartSpec(chart_type="bar", result_ref=tool, x="unit_id", y=["expected_benefit_usd"],
                          title="Candidate benefit by unit (a hypothesis from assumed costs, synthetic)")]
    return []


def growth_charts(results: dict[str, ToolResult]) -> list[ChartSpec]:
    """Scores for customers inside the training conditions only; the others are not drawn."""
    res = results.get("find_growth_opportunities")
    names = {c.name for c in res.columns} if res else set()
    if not {"customer_id", "probability", "applicability"} <= names:
        return []
    rows = [r for r in res.rows if r["applicability"] != "material_ood"]
    if not rows:
        return []
    results["growth_usable"] = res.model_copy(update={"rows": rows})
    return [ChartSpec(chart_type="bar", result_ref="growth_usable", x="customer_id", y=["probability"],
                      forecast_columns=["probability"],
                      title="Model score of review candidates inside training conditions (synthetic)")]


def _derived(source: ToolResult, columns: list[tuple], rows: list[dict]) -> ToolResult:
    return ToolResult(data_build_id=source.data_build_id, rows=rows, warnings=source.warnings,
                      columns=[Column(name=n, type=t, unit=u) for n, t, u in columns])


def forecast_charts(results: dict[str, ToolResult]) -> list[ChartSpec]:
    """For one dealer: the forecast with its interval beside the target, and the arithmetic of the shortfall."""
    pred = results.get("predict_dealer_risk")
    if not (pred and pred.rows):
        return []
    r, out = pred.rows[0], []
    window = f"{r['window_start']} to {r['window_end']}"
    forecast = [c for c in ("forecast_low_80_usd", "forecast_revenue_usd", "forecast_high_80_usd") if r.get(c) is not None]
    if forecast and r.get("target_usd") is not None:
        out.append(ChartSpec(chart_type="bar", result_ref="predict_dealer_risk", x="dealer_id",
                             y=[*forecast, "target_usd"], forecast_columns=forecast,
                             title=f"Revenue forecast and nominal 80% interval against target, {window} (provisional, "
                                   "synthetic)"))
    if (r.get("projected_shortfall_usd") or 0) > 0 and r.get("target_usd") is not None:
        results["shortfall_bridge"] = _derived(pred, [("component", "string", None), ("amount_usd", "number", "USD")], [
            {"component": "Target", "amount_usd": r["target_usd"]},
            {"component": "Less forecast revenue", "amount_usd": -r["forecast_revenue_usd"]}])
        out.append(ChartSpec(chart_type="waterfall", result_ref="shortfall_bridge", x="component", y=["amount_usd"],
                             title=f"Target less forecast revenue: the projected shortfall, {window} (synthetic)"))
    return out


def inventory_charts(results: dict[str, ToolResult]) -> list[ChartSpec]:
    res = results.get("get_inventory_health")
    if not (res and res.rows):
        return []
    dates = sorted({str(r["snapshot_date"]) for r in res.rows})
    when = f"stock on {', '.join(dates)} (synthetic)"
    if len({r["dealer_id"] for r in res.rows}) == 1:
        return [ChartSpec(chart_type="bar", result_ref="get_inventory_health", x="product_family",
                          y=["units_on_hand", "aged_units"], title=f"Units and aged units by family, {when}")]
    out = [ChartSpec(chart_type="scatter", result_ref="get_inventory_health", x="units_on_hand", y=["aged_units"],
                     title=f"Aged units against units on hand by dealer and family, {when}")]
    if len(dates) == 1:
        out.append(ChartSpec(chart_type="heatmap", result_ref="get_inventory_health", x="product_family",
                             series="dealer_id", y=["aged_units"], title=f"Aged units by dealer and family, {when}"))
    return out


def pipeline_chart(res: ToolResult) -> list[ChartSpec]:
    if not res.rows or any(r.get("stage") is None for r in res.rows):
        return []
    values = [r["value"] for r in res.rows]
    # a funnel is only honest when the stages shrink: current-stage counts often do not
    kind = "funnel" if all(a >= b for a, b in zip(values, values[1:])) else "bar"
    return [ChartSpec(chart_type=kind, result_ref="query_metrics", x="stage", y=["value"],
                      title="Open opportunities by current CRM stage (synthetic)")]


def outcome_chart(results: dict[str, ToolResult]) -> list[ChartSpec]:
    res = results.get("get_action_outcomes")
    if not (res and res.rows):
        return []
    r = res.rows[0]  # the latest recorded outcome
    results["outcome_before_after"] = _derived(res, [("phase", "string", None), ("value", "number", r["unit"])], [
        {"phase": "Before", "value": r["baseline_value"]}, {"phase": "After", "value": r["follow_up_value"]}])
    return [ChartSpec(chart_type="before_after", result_ref="outcome_before_after", x="phase", y=["value"],
                      title=f"{r['action_id']} {r['metric']}: simulated before and after, no control group")]
