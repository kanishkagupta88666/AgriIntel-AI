"""Dashboard data access: the shared metric service, nothing else.

Every number shown on the Command Center comes from `services.metrics` for one `Scope`. The only values derived here are
counts of dealers from `get_dealer_performance` rows and the default reporting window. No sample data is loaded.
"""
from datetime import date
from pathlib import Path

import duckdb

from contracts.models import Column, EvidenceRecord, Scope, ToolResult
from database import paths
from services import metrics

WINDOW_MONTHS = 3          # headline reporting window: last 3 complete months
TREND_MONTHS = 12          # months of history drawn
HORIZON_MONTHS = 3         # target months drawn beyond as_of (C0.4)


def _month_end(d: date) -> date:
    nxt = date(d.year + (d.month == 12), d.month % 12 + 1, 1)
    return date.fromordinal(nxt.toordinal() - 1)


def add_months(d: date, n: int) -> date:
    i = d.year * 12 + d.month - 1 + n
    return date(i // 12, i % 12 + 1, 1)


def last_complete_month_end(as_of: date) -> date:
    return as_of if as_of == _month_end(as_of) else _month_end(add_months(as_of, -1))


def window(as_of: date, months: int = WINDOW_MONTHS) -> tuple[date, date]:
    end = last_complete_month_end(as_of)
    return add_months(end.replace(day=1), -(months - 1)), end


def with_window(scope: Scope) -> Scope:
    """The scope with the default 3-month window filled in when the caller gave none."""
    if scope.period_start and scope.period_end:
        return scope
    start, end = window(scope.as_of_date)
    return scope.model_copy(update={"period_start": scope.period_start or start, "period_end": scope.period_end or end})


def kpis(scope: Scope, root: Path | None = None) -> ToolResult:
    """One row: retail revenue, target, attainment and dealer counts for the window. Projected shortfall is not here:
    it belongs to the separate rolling forecast window."""
    scope = with_window(scope)
    sales = metrics.get_sales_metrics(scope, "total", root=root)
    perf = metrics.get_dealer_performance(scope, root=root)
    if sales.data_build_id != perf.data_build_id:
        raise ValueError("Published snapshot changed during KPI calculation")
    tot = sales.rows[0] if sales.rows else {}
    with_target = [r for r in perf.rows if r["retail_attainment"] is not None]
    cols = [Column(name="retail_revenue_usd", type="number", unit="USD"),
            Column(name="wholesale_revenue_usd", type="number", unit="USD"),
            Column(name="target_retail_usd", type="number", unit="USD"),
            Column(name="retail_attainment", type="number", unit="ratio"),
            Column(name="dealers_below_target", type="integer", unit="dealers"),
            Column(name="dealers_with_target", type="integer", unit="dealers")]
    row = {"wholesale_revenue_usd": tot.get("wholesale_revenue_usd"),
           "retail_revenue_usd": tot.get("retail_revenue_usd"), "target_retail_usd": tot.get("target_retail_usd"),
           "retail_attainment": tot.get("retail_attainment"),
           "dealers_below_target": sum(r["retail_attainment"] < 1 for r in with_target),
           "dealers_with_target": len(with_target)}
    evidence = list(sales.evidence) + [e for e in perf.evidence if e.evidence_id not in {x.evidence_id for x in sales.evidence}]
    return ToolResult(data_build_id=sales.data_build_id, columns=cols, rows=[row] if sales.rows else [], evidence=evidence,
                      warnings=list(dict.fromkeys(sales.warnings + perf.warnings)))


def trend(scope: Scope, root: Path | None = None) -> ToolResult:
    """Monthly retail revenue and target: 12 complete months, then the target months after as_of. Months after as_of have
    a target and a null actual; dealer forecasts use a separate three-month horizon."""
    end = last_complete_month_end(scope.as_of_date)
    start = add_months(end.replace(day=1), -(TREND_MONTHS - 1))
    stop = _month_end(add_months(scope.as_of_date.replace(day=1), HORIZON_MONTHS))
    sc = scope.model_copy(update={"period_start": start, "period_end": stop})
    return metrics.get_sales_metrics(sc, "month", root=root)


def dealers(scope: Scope, root: Path | None = None) -> ToolResult:
    return metrics.get_dealer_performance(with_window(scope), root=root)


def inventory(scope: Scope, root: Path | None = None) -> ToolResult:
    return metrics.get_inventory_health(scope, root=root)


def options(root: Path | None = None) -> dict[str, list[str]]:
    """Filter choices from the snapshot's dimension tables (read-only)."""
    active = paths.read_active(root)
    if not active:
        raise metrics.SnapshotUnavailable("no snapshot published")
    db = paths.gold_dir(root) / active["data_build_id"] / "warehouse.duckdb"
    con = duckdb.connect(str(db), read_only=True)
    try:
        q = lambda sql: [r[0] for r in con.execute(sql).fetchall()]  # noqa: E731
        return {"territory": q("SELECT territory_id FROM territory ORDER BY 1"),
                "dealer": q("SELECT dealer_id FROM dealer ORDER BY 1"),
                "family": q("SELECT DISTINCT product_family FROM product ORDER BY 1"),
                "hp_band": q("SELECT DISTINCT hp_band FROM product ORDER BY 1")}
    finally:
        con.close()
