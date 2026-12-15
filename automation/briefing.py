"""Morning brief: a plain-text summary built only from the metric service and the data-health report."""
from pathlib import Path

from contracts.models import Scope
from ui import data, health
from ui.components import fmt_value


def morning_brief(scope: Scope, root: Path | None = None, *, expected_build=None) -> str:
    k = data.kpis(scope, root)
    d = data.dealers(scope, root)
    h = health.load(root)
    if k.data_build_id != d.data_build_id or (expected_build and k.data_build_id != expected_build) or (h and h.build_id != k.data_build_id):
        raise ValueError("Published snapshot changed during briefing")
    start, end = data.window(scope.as_of_date)
    row = k.rows[0] if k.rows else {}
    lines = [f"AgriIntel AI morning brief · as of {scope.as_of_date} · build {k.data_build_id} · synthetic data",
             f"Window: {start} to {end} (last 3 complete months)",
             f"Retail revenue {fmt_value(row.get('retail_revenue_usd'), 'USD')} against a target of {fmt_value(row.get('target_retail_usd'), 'USD')} "
             f"({fmt_value(row.get('retail_attainment'), 'ratio')} attainment).",
             f"{row.get('dealers_below_target')} of {row.get('dealers_with_target')} dealers with a target are below it.",
             "Dealers furthest behind (observed):"]
    for r in [r for r in d.rows if r["retail_attainment"] is not None][:3]:
        lines.append(f"- {r['dealer_id']}: {fmt_value(r['retail_attainment'], 'ratio')} of target, gap {fmt_value(r['realized_gap_usd'], 'USD')}")
    if not h or not h.models.get("forecast model"):
        lines.append("Not available: projected shortfall and forecasts (no forecast model published).")
    else:
        lines.append("Observations only. See the dashboard for provisional forecast rankings.")
    if h and h.stale:
        lines.append(f"Data is {h.freshness_days} days old (stale).")
    lines += [f"Warning: {w}" for w in k.warnings[:3]]
    return "\n".join(lines)
