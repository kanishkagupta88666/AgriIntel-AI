"""C4 adapters. All commercial quantities come from the shared analytical service."""
import streamlit as st

from services import metrics
from ui.charts_extra import render_contributions
from ui.components import export_buttons, fmt_value, unavailable_tile


def checked(result, active):
    if result.error or result.data_build_id != active.data_build_id:
        raise ValueError("Result unavailable or snapshot changed. Refresh the workspace.")
    for evidence in result.evidence:
        if evidence.model_id and evidence.model_id not in (active.risk_model_id, active.forecast_model_id):
            raise ValueError("Model version changed. Refresh the workspace.")
    return result


def outlook(active, scope):
    if not (active.risk_model_id and active.forecast_model_id):
        unavailable_tile("Projected shortfall", "No forecast model is published for this snapshot.")
        return
    if scope.product_family or scope.hp_band:
        st.info("Clear the product filters to view dealer-level forecasts.")
        return
    try:
        ranks = checked(metrics.rank_risks(scope, limit=20), active)
        if not ranks.rows:
            st.info("No dealers with usable targets for this forecast window.")
            return
        st.subheader("Projected exposure · next three complete months")
        st.warning("Provisional models on synthetic data. CRM timing remains under review. Attribution does not establish cause.")
        st.caption(f"Risk {active.risk_model_id} · Revenue {active.forecast_model_id}")
        st.dataframe([{k: r[k] for k in ("rank", "dealer_id", "risk_probability", "target_usd",
                      "forecast_revenue_usd", "projected_shortfall_usd")} for r in ranks.rows], hide_index=True)
        export_buttons("rankings", ranks)
        for message in ranks.warnings:
            st.caption(message)
        dealer = st.selectbox("Inspect dealer forecast", [r["dealer_id"] for r in ranks.rows])
        selected = next(r for r in ranks.rows if r["dealer_id"] == dealer)
        detail = checked(metrics.predict_dealer_risk(scope.model_copy(update={"dealer_id": dealer})), active)
        row = next(r for r in detail.rows if r["prediction_id"] == selected["prediction_id"])
        st.caption(f'{row["window_start"]} to {row["window_end"]} · {row["evaluation_role"]}')
        for tile, (label, key, unit) in zip(st.columns(3), [
                ("Miss probability", "risk_probability", "probability"),
                ("Forecast revenue", "forecast_revenue_usd", "USD"),
                ("Projected shortfall", "projected_shortfall_usd", "USD")]):
            tile.metric(label, fmt_value(row[key], unit))
        st.caption(f'80% forecast interval · {fmt_value(row["forecast_low_80_usd"], "USD")} to '
                   f'{fmt_value(row["forecast_high_80_usd"], "USD")}')
        export_buttons("forecast", detail)
        bridge = shortfall_bridge(detail, row)
        if bridge:
            parts, waterfall = bridge
            st.plotly_chart(waterfall, width="stretch")
            export_buttons("shortfall", parts, waterfall)
        attribution = checked(metrics.explain_prediction(row["prediction_id"]), active)
        drivers = attribution.model_copy(update={"rows": [r for r in attribution.rows if r["rank"] is not None]})
        fig = render_contributions(drivers, "feature", "contribution_logodds", "Risk drivers · signed SHAP")
        st.plotly_chart(fig, width="stretch")
        export_buttons("shap", attribution, fig)
    except (AttributeError, ImportError, OSError, RuntimeError, ValueError, KeyError, StopIteration):
        st.warning("Forecast or explanation unavailable. Check the published models and C4 service versions.")


def shortfall_bridge(detail, row):
    """Reconcile a positive shortfall to the published target and point prediction, without causal attribution."""
    from contracts.models import Column, ToolResult

    if not row["projected_shortfall_usd"] or row["forecast_revenue_usd"] is None or row["target_usd"] is None:
        return None
    parts = ToolResult(data_build_id=detail.data_build_id, evidence=detail.evidence,
                       columns=[Column(name="component", type="string"), Column(name="amount", type="number", unit="USD")],
                       rows=[{"component": "Planned target", "amount": row["target_usd"]},
                             {"component": "Less forecast", "amount": -row["forecast_revenue_usd"]}])
    fig = render_contributions(parts, "component", "amount", "Projected shortfall · USD", kind="waterfall",
                               total=row["projected_shortfall_usd"], tol=0.011)
    return parts, fig
