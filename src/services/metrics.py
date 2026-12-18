"""Shared business metrics over the published snapshot (C4, README section 9).

Called directly by the dashboard and wrapped by the MCP server. Every function takes a `Scope`
and returns a `ToolResult` built from one data build; all rows are SYNTHETIC.

Rules that hold in every function
- The snapshot is opened read-only and used for the whole call (one build ID per result).
- Point in time: sales and shipments after `scope.as_of_date` are invisible, and a target is
  used only if it was planned on or before that date. Targets are plans, never observations.
- Retail revenue is net of discount. Wholesale revenue is invoice value dated by receipt and
  excludes historical receipts of opening stock (C0.1).
- An undefined ratio (zero or missing target, no sales) is None plus a warning, never 0.
- Unknown IDs, a scope beyond the snapshot, or periods that are not whole months raise `ScopeError`.
"""
from calendar import monthrange
from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import duckdb

from contracts.models import Column, EvidenceRecord, Scope, ToolResult
from database import paths

GRAINS = ("month", "quarter", "year", "total")


class ScopeError(ValueError):
    """The scope names something that does not exist or cannot be answered from this snapshot."""


class SnapshotUnavailable(RuntimeError):
    """Nothing has been published at the data root yet."""


class ModelUnavailable(RuntimeError):
    """No risk and forecast model is published for the active snapshot."""


# ----------------------------------------------------------------------------- plumbing
class _Snap:
    def __init__(self, con, build_id: str, as_of: date, history_start: date):
        self.con, self.build_id, self.as_of, self.history_start = con, build_id, as_of, history_start

    def rows(self, sql: str, params=()):
        return self.con.execute(sql, list(params)).fetchall()


@contextmanager
def _open(root: Path | None):
    active = paths.read_active(root)
    if not active:
        raise SnapshotUnavailable(f"no snapshot published under {paths.gold_dir(root)}")
    db = paths.gold_dir(root) / active["data_build_id"] / "warehouse.duckdb"
    con = duckdb.connect(str(db), read_only=True)
    try:
        build_id, as_of, hist = con.execute(
            "SELECT data_build_id, as_of_date, history_start FROM build_info").fetchone()
        as_of, hist = _as_date(as_of), _as_date(hist)  # the first published build stored these as text
        if build_id != active["data_build_id"]:
            raise SnapshotUnavailable(f"{db} holds build {build_id}, active.json names {active['data_build_id']}")
        yield _Snap(con, build_id, as_of, hist)
    finally:
        con.close()


def _as_date(x) -> date:
    return x if isinstance(x, date) else date.fromisoformat(str(x))


def _check_scope(s: _Snap, scope: Scope) -> None:
    if scope.as_of_date > s.as_of:
        raise ScopeError(f"as_of_date {scope.as_of_date} is after the snapshot's last date {s.as_of}")
    for value, table, col in ((scope.territory_id, "territory", "territory_id"), (scope.dealer_id, "dealer", "dealer_id"),
                              (scope.product_family, "product", "product_family"), (scope.hp_band, "product", "hp_band")):
        if value is not None and not s.rows(f'SELECT 1 FROM {table} WHERE {col} = ? LIMIT 1', [value]):
            raise ScopeError(f"unknown {col} {value!r}")


def _dealer_where(scope: Scope, alias: str = "d"):
    sql, params = [], []
    for col, val in (("territory_id", scope.territory_id), ("dealer_id", scope.dealer_id)):
        if val is not None:
            sql.append(f"{alias}.{col} = ?"); params.append(val)
    return sql, params


def _product_where(scope: Scope, alias: str = "p"):
    sql, params = [], []
    for col, val in (("product_family", scope.product_family), ("hp_band", scope.hp_band)):
        if val is not None:
            sql.append(f"{alias}.{col} = ?"); params.append(val)
    return sql, params


def _where(parts) -> str:
    return " AND ".join(["TRUE", *parts])


def _month_end(d: date) -> date:
    return date(d.year, d.month, monthrange(d.year, d.month)[1])


def _add_months(d: date, n: int) -> date:
    i = d.year * 12 + d.month - 1 + n
    return date(i // 12, i % 12 + 1, 1)


def _last_complete_month_end(as_of: date) -> date:
    return as_of if as_of == _month_end(as_of) else _month_end(_add_months(as_of.replace(day=1), -1))


def _whole_months(start: date, end: date) -> list[date]:
    if start.day != 1 or end != _month_end(end):
        raise ScopeError("periods must be whole months: period_start on the 1st, period_end on a month end")
    out, m = [], start
    while m <= end:
        out.append(m)
        m = _add_months(m, 1)
    return out


def _usd(x) -> float | None:
    return None if x is None else round(float(x), 2)


def _ratio(num, den):
    return None if num is None or den is None or den <= 0 else float(num) / float(den)


def _evidence(s: _Snap, cls: str, metric: str, value, unit: str, scope: Scope) -> EvidenceRecord:
    return EvidenceRecord(evidence_class=cls, metric=metric, value=value, unit=unit, scope=scope,
                          source_kind="synthetic", data_build_id=s.build_id)


def _unavailable(s: _Snap, cls: str, metric: str, unit: str, scope: Scope, availability: str) -> EvidenceRecord:
    """G-16: a value that does not exist is stated as such (missing, undefined, not_applicable), never as 0."""
    return EvidenceRecord(evidence_class=cls, metric=metric, value=None, unit=unit, scope=scope, source_kind="synthetic",
                          data_build_id=s.build_id, availability=availability)


def _result(s: _Snap, root: Path | None, columns, rows, evidence, warnings) -> ToolResult:
    """Attach freshness: current only if the build served is still the active one when the answer is assembled."""
    active = paths.read_active(root)
    if not active or not active.get("published_at"):
        return ToolResult(data_build_id=s.build_id, columns=columns, rows=rows, evidence=evidence, warnings=warnings)  # unknown
    published = datetime.fromisoformat(active["published_at"])
    fresh = "current" if active["data_build_id"] == s.build_id else "stale"
    return ToolResult(data_build_id=s.build_id, columns=columns, rows=rows, evidence=evidence, warnings=warnings,
                      freshness=fresh, snapshot_published_at=published)


# ----------------------------------------------------------------------------- sales metrics
def _monthly(s: _Snap, scope: Scope, first: date, last: date):
    """Per-month retail, wholesale and (planned-by-as-of) target sums for the scope."""
    dw, dp = _dealer_where(scope)
    pw, pp = _product_where(scope)
    cutoff = scope.as_of_date
    retail = {m: (n, v) for m, n, v in s.rows(f"""
        SELECT date_trunc('month', r.sale_date)::DATE, count(*), sum(r.retail_usd)
        FROM retail_sale r JOIN dealer d USING (dealer_id) JOIN equipment_unit u USING (unit_id)
        JOIN product p ON p.product_id = u.product_id
        WHERE {_where(dw + pw)} AND r.sale_date BETWEEN ? AND ? AND r.sale_date <= ? GROUP BY 1""",
                                              dp + pp + [first, _month_end(last), cutoff])}
    wholesale = {m: v for m, v in s.rows(f"""
        SELECT date_trunc('month', w.received_on)::DATE, sum(w.invoice_usd)
        FROM wholesale_shipment w JOIN dealer d USING (dealer_id) JOIN equipment_unit u USING (unit_id)
        JOIN product p ON p.product_id = u.product_id
        WHERE {_where(dw + pw)} AND NOT w.is_historical_receipt AND w.received_on BETWEEN ? AND ?
          AND w.received_on <= ? GROUP BY 1""", dp + pp + [first, _month_end(last), cutoff])}
    target = {}
    if scope.hp_band is None:  # targets exist per dealer and family only
        tw, tparams = [], []
        if scope.product_family is not None:
            tw.append("t.product_family = ?"); tparams.append(scope.product_family)
        target = {m: v for m, v in s.rows(f"""
            SELECT t.month, sum(t.target_retail_usd) FROM sales_target t JOIN dealer d USING (dealer_id)
            WHERE {_where(dw + tw)} AND t.month BETWEEN ? AND ? AND t.planned_on <= ? GROUP BY 1""",
                                          dp + tparams + [first, last, cutoff])}
    return retail, wholesale, target


def _periods(months: list[date], grain: str):
    if grain == "total":
        return [(months[0], _month_end(months[-1]), months)]
    size = {"month": 1, "quarter": 3, "year": 12}[grain]
    if grain != "month" and (len(months) % size or (months[0].month - 1) % size):
        raise ScopeError(f"grain {grain!r} needs whole {grain}s: align period_start and period_end")
    return [(months[i], _month_end(months[i + size - 1]), months[i:i + size]) for i in range(0, len(months), size)]


def get_sales_metrics(scope: Scope, grain: str = "month", *, root: Path | None = None) -> ToolResult:
    """Retail and wholesale revenue, target and attainment by month, quarter, year or in total."""
    if grain not in GRAINS:
        raise ValueError(f"grain must be one of {GRAINS}, got {grain!r}")
    with _open(root) as s:
        _check_scope(s, scope)
        start = scope.period_start or s.history_start
        end = scope.period_end or _last_complete_month_end(scope.as_of_date)
        months = _whole_months(start, end)
        periods = _periods(months, grain)
        retail, wholesale, target = _monthly(s, scope, months[0], months[-1])
        warnings, rows = [], []
        if scope.hp_band is not None:
            warnings.append("targets are set by dealer and product family, not hp_band: target and attainment are null")
        for p_start, p_end, ms in periods:
            seen = p_start <= scope.as_of_date
            complete = p_end <= scope.as_of_date
            units = sum(retail.get(m, (0, 0))[0] for m in ms) if seen else None
            rev = sum((retail.get(m, (0, Decimal(0)))[1] for m in ms), Decimal(0)) if seen else None
            whs = sum((wholesale.get(m, Decimal(0)) for m in ms), Decimal(0)) if seen else None
            tgts = [target[m] for m in ms if m in target]
            tgt = sum(tgts, Decimal(0)) if tgts else None
            att = _ratio(rev, tgt) if complete else None
            if not complete and tgt is not None:
                warnings.append(f"{p_start}: period ends after as_of_date {scope.as_of_date}; attainment is null "
                                "(targets are plans, not results)")
            elif complete and att is None and scope.hp_band is None:
                warnings.append(f"{p_start}: target is zero or missing; attainment is null")
            rows.append({"period_start": p_start, "period_end": p_end, "is_complete": complete, "retail_units": units,
                         "retail_revenue_usd": _usd(rev), "wholesale_revenue_usd": _usd(whs),
                         "target_retail_usd": _usd(tgt), "retail_attainment": att})
        eff = scope.model_copy(update={"period_start": start, "period_end": end})
        done = [r for r in rows if r["is_complete"]]
        evid = []
        if done:
            rev_t = sum(r["retail_revenue_usd"] for r in done)
            evid += [_evidence(s, "observation", "retail_revenue_usd", round(rev_t, 2), "USD", eff),
                     _evidence(s, "observation", "wholesale_revenue_usd", round(sum(r["wholesale_revenue_usd"] for r in done), 2), "USD", eff)]
            tg = [r["target_retail_usd"] for r in done if r["target_retail_usd"] is not None]
            na = "not_applicable" if scope.hp_band is not None else "missing"   # targets are not set by hp_band
            if tg:
                evid.append(_evidence(s, "synthetic_policy", "target_retail_usd", round(sum(tg), 2), "USD", eff))
                if sum(tg) > 0 and len(tg) == len(done):
                    evid.append(_evidence(s, "observation", "retail_attainment", rev_t / sum(tg), "ratio", eff))
                else:
                    evid.append(_unavailable(s, "observation", "retail_attainment", "ratio", eff,
                                             "undefined" if sum(tg) <= 0 else "missing"))
            else:
                evid += [_unavailable(s, "synthetic_policy", "target_retail_usd", "USD", eff, na),
                         _unavailable(s, "observation", "retail_attainment", "ratio", eff, na)]
        cols = [Column(name="period_start", type="date"), Column(name="period_end", type="date"),
                Column(name="is_complete", type="boolean"), Column(name="retail_units", type="integer", unit="units"),
                Column(name="retail_revenue_usd", type="number", unit="USD"),
                Column(name="wholesale_revenue_usd", type="number", unit="USD"),
                Column(name="target_retail_usd", type="number", unit="USD"),
                Column(name="retail_attainment", type="number", unit="ratio")]
        return _result(s, root, cols, rows, evid, warnings)


# ----------------------------------------------------------------------------- dealer performance
def get_dealer_performance(scope: Scope, *, root: Path | None = None) -> ToolResult:
    """One row per dealer in scope, worst attainment first. Default window: the last 3 complete months."""
    with _open(root) as s:
        _check_scope(s, scope)
        end = scope.period_end or _last_complete_month_end(scope.as_of_date)
        start = scope.period_start or _add_months(end.replace(day=1), -2)
        if end > scope.as_of_date:
            raise ScopeError("performance covers the past: period_end is after as_of_date")
        months = _whole_months(start, end)
        dw, dp = _dealer_where(scope)
        pw, pp = _product_where(scope)
        dealers = s.rows(f"SELECT d.dealer_id, d.territory_id, d.size_band FROM dealer d WHERE {_where(dw)} ORDER BY 1", dp)
        retail = {d: (n, v) for d, n, v in s.rows(f"""
            SELECT r.dealer_id, count(*), sum(r.retail_usd) FROM retail_sale r JOIN dealer d USING (dealer_id)
            JOIN equipment_unit u USING (unit_id) JOIN product p ON p.product_id = u.product_id
            WHERE {_where(dw + pw)} AND r.sale_date BETWEEN ? AND ? GROUP BY 1""", dp + pp + [start, end])}
        wholesale = {d: v for d, v in s.rows(f"""
            SELECT w.dealer_id, sum(w.invoice_usd) FROM wholesale_shipment w JOIN dealer d USING (dealer_id)
            JOIN equipment_unit u USING (unit_id) JOIN product p ON p.product_id = u.product_id
            WHERE {_where(dw + pw)} AND NOT w.is_historical_receipt AND w.received_on BETWEEN ? AND ?
            GROUP BY 1""", dp + pp + [start, end])}
        target = {}
        warnings = []
        if scope.hp_band is None:
            tw, tparams = [], []
            if scope.product_family is not None:
                tw.append("t.product_family = ?"); tparams.append(scope.product_family)
            target = {d: v for d, v in s.rows(f"""
                SELECT t.dealer_id, sum(t.target_retail_usd) FROM sales_target t JOIN dealer d USING (dealer_id)
                WHERE {_where(dw + tw)} AND t.month BETWEEN ? AND ? AND t.planned_on <= ? GROUP BY 1""",
                                              dp + tparams + [months[0], months[-1], scope.as_of_date])}
        else:
            warnings.append("targets are set by dealer and product family, not hp_band: target and attainment are null")
        rows = []
        for dealer_id, terr, size in dealers:
            n, rev = retail.get(dealer_id, (0, Decimal(0)))
            tgt = target.get(dealer_id)
            att = _ratio(rev, tgt)
            if att is None and scope.hp_band is None:
                warnings.append(f"{dealer_id}: {'no target rows' if tgt is None else 'target is zero'} in "
                                f"{months[0]} to {end}; attainment is null")
            rows.append({"dealer_id": dealer_id, "territory_id": terr, "size_band": size, "period_start": months[0],
                         "period_end": end, "retail_units": n, "retail_revenue_usd": _usd(rev),
                         "wholesale_revenue_usd": _usd(wholesale.get(dealer_id, Decimal(0))),
                         "target_retail_usd": _usd(tgt), "retail_attainment": att,
                         "realized_gap_usd": None if tgt is None else _usd(max(tgt - rev, Decimal(0)))})
        rows.sort(key=lambda r: (r["retail_attainment"] is None, r["retail_attainment"] or 0.0, r["dealer_id"]))
        evid = []
        for r in rows:
            one = scope.model_copy(update={"dealer_id": r["dealer_id"], "period_start": months[0], "period_end": end})
            evid.append(_evidence(s, "observation", "retail_revenue_usd", r["retail_revenue_usd"], "USD", one))
            na = "not_applicable" if scope.hp_band is not None else "missing"
            if r["target_retail_usd"] is not None:
                evid.append(_evidence(s, "synthetic_policy", "target_retail_usd", r["target_retail_usd"], "USD", one))
            else:
                evid.append(_unavailable(s, "synthetic_policy", "target_retail_usd", "USD", one, na))
            if r["retail_attainment"] is not None:
                evid.append(_evidence(s, "observation", "retail_attainment", r["retail_attainment"], "ratio", one))
            else:
                evid.append(_unavailable(s, "observation", "retail_attainment", "ratio", one,
                                         "undefined" if r["target_retail_usd"] is not None and scope.hp_band is None else na))
        cols = [Column(name="dealer_id", type="string"), Column(name="territory_id", type="string"),
                Column(name="size_band", type="string"), Column(name="period_start", type="date"),
                Column(name="period_end", type="date"), Column(name="retail_units", type="integer", unit="units"),
                Column(name="retail_revenue_usd", type="number", unit="USD"),
                Column(name="wholesale_revenue_usd", type="number", unit="USD"),
                Column(name="target_retail_usd", type="number", unit="USD"),
                Column(name="retail_attainment", type="number", unit="ratio"),
                Column(name="realized_gap_usd", type="number", unit="USD")]
        return _result(s, root, cols, rows, evid, warnings)


# ----------------------------------------------------------------------------- inventory health
def get_inventory_health(scope: Scope, aging_days: int = 180, floorplan_days: int = 30, *,
                         root: Path | None = None) -> ToolResult:
    """Stock by dealer and family at the latest weekly snapshot on or before as_of_date.

    Aged units are older than `aging_days` by TOTAL age since original receipt (`days_in_stock`);
    `avg_days_at_dealer` is shown separately. Floor-plan units are those expiring within
    `floorplan_days` of the snapshot date, including any already expired.
    """
    with _open(root) as s:
        _check_scope(s, scope)
        dw, dp = _dealer_where(scope)
        pw, pp = _product_where(scope)
        snap_date = s.rows("SELECT max(snapshot_date) FROM inventory_snapshot WHERE snapshot_date <= ?", [scope.as_of_date])[0][0]
        if snap_date is None:
            raise ScopeError(f"no inventory snapshot on or before {scope.as_of_date}")
        end = _last_complete_month_end(scope.as_of_date)
        start = _add_months(end.replace(day=1), -2)
        sold = {(d, f): n for d, f, n in s.rows(f"""
            SELECT r.dealer_id, p.product_family, count(*) FROM retail_sale r JOIN dealer d USING (dealer_id)
            JOIN equipment_unit u USING (unit_id) JOIN product p ON p.product_id = u.product_id
            WHERE {_where(dw + pw)} AND r.sale_date BETWEEN ? AND ? GROUP BY 1, 2""", dp + pp + [start, end])}
        stock = s.rows(f"""
            SELECT i.dealer_id, p.product_family, count(*), avg(i.days_in_stock), avg(i.days_at_dealer),
                   count(*) FILTER (WHERE i.days_in_stock > ?),
                   count(*) FILTER (WHERE i.floorplan_expiry_on IS NOT NULL
                                    AND i.floorplan_expiry_on <= i.snapshot_date + CAST(? AS INTEGER))
            FROM inventory_snapshot i JOIN dealer d USING (dealer_id) JOIN product p ON p.product_id = i.product_id
            WHERE {_where(dw + pw)} AND i.snapshot_date = ? GROUP BY 1, 2 ORDER BY 1, 2""",
                         [aging_days, floorplan_days] + dp + pp + [snap_date])
        rows, undefined = [], 0
        for dealer_id, family, n, avg_total, avg_dealer, aged, fp in stock:
            sold_n = sold.get((dealer_id, family), 0)
            mos = n / (sold_n / 3) if sold_n else None
            undefined += mos is None
            rows.append({"dealer_id": dealer_id, "product_family": family, "snapshot_date": snap_date, "units_on_hand": n,
                         "avg_days_in_stock": round(float(avg_total), 2), "avg_days_at_dealer": round(float(avg_dealer), 2),
                         "aged_units": aged, "floorplan_expiring_units": fp, "units_sold_trailing_3m": sold_n,
                         "months_of_supply": None if mos is None else round(mos, 4)})
        warnings = [f"months_of_supply is a proxy: on-hand units / (retail units of {start} to {end} / 3), "
                    "not a demand forecast"]
        if undefined:
            warnings.append(f"months_of_supply is null for {undefined} dealer-family rows with no retail sales in the window")
        eff = scope.model_copy(update={"period_start": start, "period_end": end})
        evid = [_evidence(s, "observation", "units_on_hand", sum(r["units_on_hand"] for r in rows), "units", eff),
                _evidence(s, "observation", f"aged_units_over_{aging_days}d", sum(r["aged_units"] for r in rows), "units", eff)]
        cols = [Column(name="dealer_id", type="string"), Column(name="product_family", type="string"),
                Column(name="snapshot_date", type="date"), Column(name="units_on_hand", type="integer", unit="units"),
                Column(name="avg_days_in_stock", type="number", unit="days"),
                Column(name="avg_days_at_dealer", type="number", unit="days"),
                Column(name="aged_units", type="integer", unit="units"),
                Column(name="floorplan_expiring_units", type="integer", unit="units"),
                Column(name="units_sold_trailing_3m", type="integer", unit="units"),
                Column(name="months_of_supply", type="number", unit="months")]
        return _result(s, root, cols, rows, evid, warnings)


_PREDICTION_API = ("explain_prediction", "predict_dealer_risk", "rank_risks")


def __getattr__(name):
    """C4 keeps one import path (services.metrics.<fn>); resolved lazily so services.predictions can import this module."""
    if name in _PREDICTION_API:
        from services import predictions
        return getattr(predictions, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
