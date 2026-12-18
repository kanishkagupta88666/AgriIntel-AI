"""Integrity, lifecycle, inventory, CRM and target checks.

Every check returns CheckResult objects. status: pass | fail | warn | skip.
Any "fail" means the dataset must not be promoted (fail closed).
"""
from dataclasses import dataclass, field
from decimal import Decimal

import numpy as np
import pandas as pd

from .schema import (FORECAST_HORIZON_MONTHS, HISTORY_END, HISTORY_START, MAX_SAME_DAY_TRANSFER_SALES,
                     MOVEMENT_RANK, STAGE_RANK, TABLES)


@dataclass
class CheckResult:
    check: str
    status: str
    n_violations: int = 0
    message: str = ""
    sample: list = field(default_factory=list)


def _sample(df: pd.DataFrame, k: int = 5) -> list:
    out = df.head(k).astype(object)
    return out.where(out.notna(), None).to_dict("records")


def _res(check: str, bad, message: str = "", status_if_bad: str = "fail") -> CheckResult:
    if isinstance(bad, pd.DataFrame):
        n, sample = len(bad), _sample(bad)
    else:
        n, sample = int(bad), []
    if n == 0:
        return CheckResult(check, "pass")
    return CheckResult(check, status_if_bad, n, message, sample)


# --------------------------------------------------------------------------- schema

def _is_str_series(s: pd.Series) -> pd.Series:
    if isinstance(s.dtype, pd.StringDtype):
        return pd.Series(True, index=s.index)
    return s.map(lambda v: isinstance(v, str))


def _type_errors(s: pd.Series, kind: str) -> tuple[pd.Series, str]:
    """Boolean mask of non-null values that violate the declared kind."""
    nn = s.notna()
    if kind in ("id", "str", "fips"):
        ok = _is_str_series(s)
        if kind == "fips":
            ok = ok & s.astype(str).str.fullmatch(r"\d{5}").fillna(False).astype(bool)
            return nn & ~ok, "must be a 5-digit string"
        return nn & ~ok, "must be a string"
    if kind == "date":
        if pd.api.types.is_datetime64_any_dtype(s):
            return pd.Series(False, index=s.index), ""
        if pd.api.types.is_numeric_dtype(s) or pd.api.types.is_bool_dtype(s):
            return nn, "numeric value in date column"
        parsed = pd.to_datetime(s, errors="coerce")
        return nn & parsed.isna(), "unparseable date"
    if kind == "money":
        if pd.api.types.is_bool_dtype(s):
            return nn, "boolean in money column"
        if pd.api.types.is_integer_dtype(s):
            return pd.Series(False, index=s.index), ""
        if pd.api.types.is_float_dtype(s):
            return nn, "float money is not allowed (use DECIMAL(18,2) or integer cents)"
        ok = s.map(lambda v: isinstance(v, (Decimal, int)) and not isinstance(v, bool))
        return nn & ~ok, "money must be Decimal or integer"
    if kind == "int":
        if pd.api.types.is_integer_dtype(s) and not pd.api.types.is_bool_dtype(s):
            return pd.Series(False, index=s.index), ""
        if pd.api.types.is_float_dtype(s) and not pd.api.types.is_bool_dtype(s):
            fractional = s.notna() & (s % 1 != 0)
            if not fractional.any():
                return pd.Series(False, index=s.index), ""
            return fractional, "whole-valued integer or null required"
        return nn, "must be an integer dtype"
    if kind == "num":
        if pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s):
            return pd.Series(False, index=s.index), ""
        ok = s.map(lambda v: isinstance(v, (Decimal, int, float)) and not isinstance(v, bool))
        return nn & ~ok, "must be numeric"
    if kind == "bool":
        if pd.api.types.is_bool_dtype(s):
            return pd.Series(False, index=s.index), ""
        return nn, "must be boolean"
    raise ValueError(kind)


def to_float(s: pd.Series) -> pd.Series:
    """Numeric view for sign/comparison checks only; never for accounting sums."""
    return pd.to_numeric(s.map(lambda v: float(v) if v is not None and not pd.isna(v) else np.nan),
                         errors="coerce")


def check_schema(tables: dict, schema: dict = TABLES) -> list[CheckResult]:
    results = []
    for name, spec in schema.items():
        if name not in tables:
            if spec.optional:
                results.append(CheckResult(f"schema.table_present.{name}", "skip", 0,
                                           "optional table absent"))
            else:
                results.append(CheckResult(f"schema.table_present.{name}", "fail", 1,
                                           "required table missing"))
            continue
        df = tables[name]
        missing = [c for c in spec.columns
                   if c not in df.columns and c not in getattr(spec, "compatibility_columns", ())]
        results.append(_res(f"schema.columns.{name}", len(missing), f"missing columns {missing}"))
        per_check = {"not_null": {}, "type": {}, "enum": {}, "nonneg": {}}
        first_bad = {}
        for col, c in spec.columns.items():
            if col not in df.columns:
                continue
            s = df[col]
            masks = {}
            if not c.nullable:
                masks["not_null"] = (s.isna(), "null in mandatory column")
            masks["type"] = _type_errors(s, c.kind)
            if c.enum is not None:
                masks["enum"] = (s.notna() & ~s.isin(c.enum), f"allowed {list(c.enum)}")
            if c.kind in ("money", "int") or c.nonneg:
                type_ok = ~masks["type"][0]
                masks["nonneg"] = (type_ok & (to_float(s.where(type_ok)) < 0), "negative value")
            for kind, (mask, why) in masks.items():
                n = int(mask.sum())
                if n:
                    per_check[kind][col] = f"{n} ({why})"
                    first_bad.setdefault(kind, df[mask])
        for kind, cols in per_check.items():
            msg = "; ".join(f"{k}: {v}" for k, v in cols.items())
            n = sum(int(v.split(" ")[0]) for v in cols.values())
            r = _res(f"schema.{kind}.{name}", n, msg)
            if n:
                r.sample = _sample(first_bad[kind])
            results.append(r)
        if not missing:
            dup = df[df.duplicated(list(spec.pk), keep=False)]
            results.append(_res(f"pk.unique.{name}", dup, f"duplicate primary key {spec.pk}"))
    for name, spec in schema.items():
        if name not in tables:
            continue
        for col, ref_table, ref_col in spec.fks:
            check = f"fk.{name}.{col}->{ref_table}.{ref_col}"
            compatibility = getattr(spec, "compatibility_columns", ())
            if col in compatibility and col not in tables[name].columns:
                continue
            if ref_table not in tables or col not in tables[name] or ref_col not in tables[ref_table]:
                results.append(CheckResult(check, "skip", 0, "referenced table or column absent"))
                continue
            child = tables[name]
            parent = set(tables[ref_table][ref_col].dropna())
            bad = child[child[col].notna() & ~child[col].isin(parent)]
            results.append(_res(check, bad, "orphan foreign key"))
    return results


def structurally_valid(results: list[CheckResult]) -> bool:
    """Domain checks need tables present, columns present and parseable types."""
    prefixes = ("schema.table_present.", "schema.columns.", "schema.type.")
    return not any(r.status == "fail" and r.check.startswith(prefixes) for r in results)


def normalize(tables: dict, schema: dict = TABLES) -> dict:
    """Copy of the tables with every declared date column as datetime64[ns]."""
    out = {}
    for name, df in tables.items():
        df = df.copy()
        spec = schema.get(name)
        for col, c in (spec.columns.items() if spec else []):
            if c.kind == "date" and col in df:
                df[col] = pd.to_datetime(df[col], errors="coerce").astype("datetime64[ns]")
        out[name] = df
    return out


# ------------------------------------------------------------------- date ranges

def horizon_month_starts(end, horizon_months=FORECAST_HORIZON_MONTHS) -> pd.DatetimeIndex:
    """First days of the complete months after `end` that a forecast scored at `end` covers."""
    return pd.date_range(pd.Timestamp(end) + pd.offsets.MonthBegin(1), periods=horizon_months, freq="MS")


def check_date_ranges(t: dict, start=HISTORY_START, end=HISTORY_END,
                      horizon_months=FORECAST_HORIZON_MONTHS) -> list[CheckResult]:
    start, end = pd.Timestamp(start), pd.Timestamp(end)
    target_end = horizon_month_starts(end, horizon_months)[-1]
    rules = [  # table, column, lower bound, upper bound
        ("dealer", "opened_on", None, end), ("customer", "registered_on", None, end),
        ("equipment_unit", "manufactured_on", None, end),
        ("fleet_ownership", "start_date", None, end), ("fleet_ownership", "end_date", None, end),
        ("wholesale_shipment", "shipped_on", None, end),
        ("retail_sale", "sale_date", start, end), ("inventory_movement", "event_date", None, end),
        ("inventory_snapshot", "snapshot_date", start, end),
        ("crm_opportunity", "created_on", start, end), ("crm_stage_event", "event_date", start, end),
        ("service_record", "service_date", start, end),
        ("parts_transaction", "transaction_date", start, end),
        ("upgrade_purchase", "purchase_date", start, end),
        ("sales_target", "month", start, target_end), ("sales_target", "planned_on", None, end),
        ("crm_activity", "activity_date", start, end),
        ("crm_close_estimate", "effective_date", start, end),
        ("financing_offer", "effective_on", start, end),
        ("financing_offer", "expires_on", None, end),
        ("product_cost", "effective_date", None, end),
        ("dealer_cost_assumption", "effective_start", None, end),
        ("dealer_cost_assumption", "effective_end", None, end),
        ("allocation_window", "planned_on", None, end),
        ("allocation_window", "window_start", None, end),
        ("allocation_window", "window_end", None, end),
        ("dealer_order", "order_date", start, end),
        ("dealer_order", "filled_on", None, end),
    ]
    results = []
    for table, col, lo, hi in rules:
        if table not in t:
            continue
        s = t[table][col]
        bad = s.notna() & (((s < lo) if lo is not None else False) |
                           ((s > hi) if hi is not None else False))
        results.append(_res(f"dates.range.{table}.{col}", t[table][bad],
                            f"outside [{lo and lo.date()}, {hi.date()}]"))
    ws, units = t["wholesale_shipment"], t["equipment_unit"]
    opening_stock = ws.unit_id.isin(units[units.origin == "opening_stock"].unit_id)
    bad = ws[(ws.received_on > end) | ((ws.received_on < start) != opening_stock)]
    results.append(_res("dates.range.wholesale_shipment.received_on", bad,
                        f"opening_stock must be received before {start.date()} (historical receipt); "
                        f"all other shipments within [{start.date()}, {end.date()}]"))
    mv = t["inventory_movement"]
    bad = mv[((mv.event_type == "opening") & (mv.event_date > start)) |
             ((mv.event_type != "opening") & (mv.event_date < start))]
    results.append(_res("dates.range.inventory_movement.opening", bad,
                        "opening events must be on/before history start; others on/after"))
    own = t["fleet_ownership"].merge(t["equipment_unit"][["unit_id", "origin"]], on="unit_id", how="left")
    bad = own[(own.start_date < start) & (own.origin != "legacy_fleet")]
    results.append(_res("dates.range.fleet_ownership.pre_history", bad,
                        "only legacy_fleet ownership may start before history"))
    return results


# --------------------------------------------------------------- equipment lifecycle

def historical_receipts(t: dict, start=HISTORY_START) -> pd.Series:
    """Mask over wholesale_shipment: pre-history receipts of opening stock (ruling C0.1)."""
    ws, units = t["wholesale_shipment"], t["equipment_unit"]
    return (ws.received_on < pd.Timestamp(start)) \
        & ws.unit_id.isin(units[units.origin == "opening_stock"].unit_id)


def check_lifecycle(t: dict) -> list[CheckResult]:
    units, ws, rs = t["equipment_unit"], t["wholesale_shipment"], t["retail_sale"]
    mv, own = t["inventory_movement"], t["fleet_ownership"]
    svc, parts = t["service_record"], t["parts_transaction"]
    results = []

    u = units[["unit_id", "origin", "manufactured_on"]].copy()
    u["n_ship"] = u.unit_id.map(ws.unit_id.value_counts()).fillna(0)
    u["n_open"] = u.unit_id.map(mv[mv.event_type == "opening"].unit_id.value_counts()).fillna(0)
    u["n_move"] = u.unit_id.map(mv.unit_id.value_counts()).fillna(0)
    u["n_own"] = u.unit_id.map(own.unit_id.value_counts()).fillna(0)
    u["sold"] = u.unit_id.isin(rs.unit_id)
    new, opening, legacy = u.origin == "new", u.origin == "opening_stock", u.origin == "legacy_fleet"
    bad = u[(new & ((u.n_ship > 1) | (u.n_open > 0)))
            | (opening & ((u.n_ship > 1) | (u.n_open != 1)))
            | (legacy & ((u.n_ship > 0) | (u.n_move > 0) | u.sold | (u.n_own == 0)))]
    results.append(_res("lifecycle.origin_consistency", bad,
                        "new: <=1 shipment, no opening; opening_stock: 1 opening event, <=1 shipment; "
                        "legacy_fleet: owned, never shipped/moved/sold new"))

    s = ws.merge(units[["unit_id", "manufactured_on"]], on="unit_id", how="left")
    bad = s[(s.shipped_on < s.manufactured_on) | (s.received_on < s.shipped_on)
            | (s.floorplan_expiry_on.notna() & (s.floorplan_expiry_on < s.received_on))]
    results.append(_res("lifecycle.shipment_chronology", bad,
                        "need manufactured_on <= shipped_on <= received_on <= floorplan_expiry_on"))

    r = rs.merge(ws[["unit_id", "received_on"]], on="unit_id", how="left") \
          .merge(units[["unit_id", "manufactured_on"]], on="unit_id", how="left")
    bad = r[(r.received_on.notna() & (r.sale_date < r.received_on)) | (r.sale_date < r.manufactured_on)]
    results.append(_res("lifecycle.retail_after_receipt", bad, "retail sale before receipt/manufacture"))
    results.append(_res("lifecycle.unique_retail_serial", rs[rs.unit_id.duplicated(keep=False)],
                        "unit retailed new more than once"))

    o = own.sort_values(["unit_id", "start_date", "ownership_id"], kind="mergesort").copy()
    o["prev_end"] = o.groupby("unit_id").end_date.shift(1)
    o["has_prev"] = o.groupby("unit_id").cumcount() > 0
    bad = o[(o.end_date.notna() & (o.end_date < o.start_date))
            | (o.has_prev & (o.prev_end.isna() | (o.start_date < o.prev_end)))]
    results.append(_res("lifecycle.ownership_intervals", bad.drop(columns=["has_prev"]),
                        "ownership intervals must be ordered and non-overlapping per unit"))

    m = rs.merge(own, left_on=["unit_id", "customer_id", "sale_date"],
                 right_on=["unit_id", "customer_id", "start_date"], how="left", indicator=True)
    bad = m[m._merge == "left_only"][["sale_id", "unit_id", "customer_id", "sale_date"]]
    results.append(_res("lifecycle.retail_opens_ownership", bad,
                        "retail sale without ownership interval starting on sale_date"))
    m = own.merge(rs[["unit_id", "sale_date"]], on="unit_id", how="inner")
    results.append(_res("lifecycle.no_ownership_before_retail", m[m.start_date < m.sale_date],
                        "ownership starts before the unit's new retail sale"))

    def _covered(events, date_col, id_col):
        e = events[[id_col, "unit_id", "customer_id", date_col]].dropna(subset=["unit_id"])
        j = e.merge(own[["unit_id", "customer_id", "start_date", "end_date"]],
                    on=["unit_id", "customer_id"], how="left")
        j["ok"] = (j.start_date <= j[date_col]) & (j.end_date.isna() | (j[date_col] <= j.end_date))
        j.loc[j.start_date.isna(), "ok"] = False
        ok = j.groupby(id_col).ok.any()
        return e[e[id_col].isin(ok[~ok].index)]

    results.append(_res("lifecycle.service_within_ownership",
                        _covered(svc, "service_date", "service_id"),
                        "service date outside an ownership interval of that customer and unit"))
    results.append(_res("lifecycle.parts_within_ownership",
                        _covered(parts, "transaction_date", "parts_id"),
                        "unit-linked parts outside an ownership interval of that customer and unit"))

    if "upgrade_purchase" in t:
        up = t["upgrade_purchase"]
        results.append(_res("lifecycle.upgrade_within_ownership",
                            _covered(up, "purchase_date", "upgrade_id"),
                            "upgrade bought outside an ownership interval of that customer and unit"))
        if "product_compatibility" in t:
            cmp_ = t["product_compatibility"]
            ok = cmp_[cmp_.status == "compatible"][["base_product_id", "upgrade_product_id"]]
            j = up.merge(t["equipment_unit"][["unit_id", "product_id"]], on="unit_id", how="left")
            j = j.merge(ok, left_on=["product_id", "upgrade_product_id"],
                        right_on=["base_product_id", "upgrade_product_id"], how="left", indicator=True)
            results.append(_res("lifecycle.upgrade_compatible", j[j._merge == "left_only"],
                                "upgrade not recorded as compatible with the unit's product"))

    h = svc.dropna(subset=["engine_hours"]).sort_values(["unit_id", "service_date", "service_id"],
                                                         kind="mergesort").copy()
    h["prev_hours"] = h.groupby("unit_id").engine_hours.shift(1)
    results.append(_res("lifecycle.engine_hours_monotonic", h[h.engine_hours < h.prev_hours],
                        "engine hours decrease over time for a unit"))

    p = parts.dropna(subset=["service_id"]).merge(
        svc[["service_id", "customer_id", "unit_id"]], on="service_id", how="inner",
        suffixes=("", "_svc"))
    bad = p[(p.customer_id != p.customer_id_svc)
            | (p.unit_id.notna() & p.unit_id_svc.notna() & (p.unit_id != p.unit_id_svc))]
    results.append(_res("lifecycle.parts_match_service", bad,
                        "parts line customer/unit differs from its work order"))
    return results


# ------------------------------------------------------------------------ inventory

def ordered_movements(mv: pd.DataFrame) -> pd.DataFrame:
    m = mv.assign(_rank=mv.event_type.map(MOVEMENT_RANK)) \
          .sort_values(["unit_id", "event_date", "_rank", "movement_id"], kind="mergesort")
    m["_from"] = m.from_dealer_id.astype(object).where(m.from_dealer_id.notna(), "")
    m["_to"] = m.to_dealer_id.astype(object).where(m.to_dealer_id.notna(), "")
    g = m.groupby("unit_id", sort=False)
    m["_loc_before"] = g._to.shift(1).fillna("")
    m["_prev_type"] = g.event_type.shift(1)
    m["_next_date"] = g.event_date.shift(-1)
    return m


def stock_intervals(mv: pd.DataFrame) -> pd.DataFrame:
    """Unit in stock at dealer from start (inclusive) to end (exclusive, NaT = still in stock),
    evaluated at end of day."""
    m = ordered_movements(mv)
    first_in = m[m._to != ""].groupby("unit_id").agg(first_in=("event_date", "first"),
                                                     first_in_type=("event_type", "first"))
    iv = m[m._to != ""][["unit_id", "_to", "event_date", "_next_date", "event_type"]].rename(
        columns={"_to": "dealer_id", "event_date": "start", "_next_date": "end",
                 "event_type": "start_type"})
    return iv.join(first_in, on="unit_id")


def check_inventory(t: dict, age_basis: str | None = None, start=HISTORY_START,
                    max_same_day=MAX_SAME_DAY_TRANSFER_SALES) -> list[CheckResult]:
    mv, ws, rs = t["inventory_movement"], t["wholesale_shipment"], t["retail_sale"]
    units, snap = t["equipment_unit"], t["inventory_snapshot"]
    results = []

    f, to, et = mv.from_dealer_id.notna(), mv.to_dealer_id.notna(), mv.event_type
    ok = (((et == "opening") | (et == "receipt")) & ~f & to) | ((et == "retail") & f & ~to) \
        | ((et == "transfer") & f & to & (mv.from_dealer_id != mv.to_dealer_id)) \
        | ((et == "adjustment") & (f ^ to))
    results.append(_res("inventory.movement_shape", mv[~ok],
                        "from/to dealer pattern inconsistent with event_type"))

    m = ordered_movements(mv)
    bad_out = (m._from != "") & (m._from != m._loc_before)
    bad_in = (m._from == "") & (m._to != "") & (m._loc_before != "")
    after_retail = m._prev_type == "retail"
    mask = bad_out | bad_in | after_retail
    bad = m[mask].assign(reason=np.select([after_retail[mask], bad_out[mask]],
                                          ["movement after retail", "unit not at from_dealer"],
                                          "unit already in stock"))
    results.append(_res("inventory.unit_state_machine",
                        bad[["movement_id", "unit_id", "event_date", "event_type", "from_dealer_id",
                             "to_dealer_id", "_loc_before", "reason"]],
                        "unit-level movement sequence impossible (sold/moved while not in stock)"))

    hist = historical_receipts(t, start)
    o = ws[hist].merge(mv[mv.event_type == "opening"], on="unit_id", how="left", suffixes=("", "_mv"))
    results.append(_res("inventory.opening_movement_link",
                        o[(o.source_event_id != o.shipment_id) | (o.to_dealer_id != o.dealer_id)],
                        "each historical receipt needs its opening movement (same shipment_id and dealer)"))

    for kind, src, id_col, date_col, dealer_side in (
            ("receipt", ws[~hist], "shipment_id", "received_on", "to_dealer_id"),
            ("retail", rs, "sale_id", "sale_date", "from_dealer_id")):
        mk = mv[mv.event_type == kind]
        dups = mk[mk.source_event_id.duplicated(keep=False)]
        j = src[[id_col, "unit_id", "dealer_id", date_col]].merge(
            mk[["movement_id", "unit_id", "event_date", dealer_side, "source_event_id"]],
            left_on=id_col, right_on="source_event_id", how="outer", indicator=True,
            suffixes=("", "_mv"))
        both = j._merge == "both"
        bad = j[~both | (both & ((j.unit_id != j.unit_id_mv) | (j[date_col] != j.event_date)
                                 | (j.dealer_id != j[dealer_side])))]
        results.append(_res(f"inventory.{kind}_movement_link", len(bad) + len(dups),
                            f"each {id_col} needs exactly one matching {kind} movement "
                            "(unit, date, dealer) and vice versa"))
        if len(bad):
            results[-1].sample = _sample(bad)

    if snap.empty:
        results.append(CheckResult("inventory.snapshot_exact_match", "fail", 1, "no snapshot rows"))
        return results
    S = np.sort(snap.snapshot_date.unique()).astype("datetime64[ns]")
    gaps = np.diff(S).astype("timedelta64[D]").astype(int)
    results.append(_res("inventory.snapshot_weekly_grid", int((gaps != 7).sum()),
                        f"snapshot dates not every 7 days; gaps {sorted(set(gaps.tolist()))}"))
    first_mv, last_mv = mv.event_date.min(), mv.event_date.max()
    six = pd.Timedelta(days=6)
    uncovered = int(pd.Timestamp(S[0]) > first_mv + six) + int(pd.Timestamp(S[-1]) < last_mv - six)
    results.append(_res("inventory.snapshot_grid_coverage", uncovered,
                        f"snapshots {pd.Timestamp(S[0]).date()}..{pd.Timestamp(S[-1]).date()} do not "
                        f"cover movements {first_mv.date()}..{last_mv.date()} within one week"))

    iv = stock_intervals(mv)
    expected = expand_intervals(iv, S)
    at_dealer = [c for c in ["days_at_dealer"] if c in snap]
    j = snap[["snapshot_date", "unit_id", "dealer_id", "days_in_stock", "floorplan_expiry_on",
              "product_id", *at_dealer]].merge(expected, on=["snapshot_date", "unit_id"], how="outer",
                                   indicator=True, suffixes=("", "_exp"))
    bad = j[(j._merge != "both") | (j.dealer_id != j.dealer_id_exp)].assign(
        reason=lambda d: np.select([d._merge == "left_only", d._merge == "right_only"],
                                   ["snapshot row not supported by movements",
                                    "unit in stock per movements but missing from snapshot"],
                                   "dealer differs from movement-derived location"))
    results.append(_res("inventory.snapshot_exact_match",
                        bad[["snapshot_date", "unit_id", "dealer_id", "dealer_id_exp", "reason"]],
                        "snapshots must equal stock derived from inventory_movement"))

    both = j[j._merge == "both"].copy()
    both = both.merge(units[["unit_id", "product_id"]], on="unit_id", how="left",
                      suffixes=("", "_unit"))
    results.append(_res("inventory.snapshot_product_matches_unit",
                        both[both.product_id != both.product_id_unit], "snapshot product_id != unit product"))

    # Opening stock with a historical receipt has a known acquisition date, so its age is exact;
    # without one the opening event only gives a lower bound.
    acquired = ws[hist].drop_duplicates("unit_id").set_index("unit_id").received_on \
        .reindex(both.unit_id).set_axis(both.index)

    def age_ok(since, since_type, observed=both.days_in_stock):
        is_open = since_type == "opening"
        age = (both.snapshot_date - since.where(~is_open | acquired.isna(), acquired)).dt.days
        return np.where(is_open & acquired.isna(), observed >= age, observed == age)

    dealer_ok, orig_ok = age_ok(both.start, both.start_type), age_ok(both.first_in, both.first_in_type)
    if age_basis in ("dealer", "original"):
        okv = dealer_ok if age_basis == "dealer" else orig_ok
        results.append(_res("inventory.days_in_stock", both[~okv][
            ["snapshot_date", "unit_id", "dealer_id", "days_in_stock", "start", "first_in"]],
            f"days_in_stock inconsistent with declared basis '{age_basis}'"))
    elif dealer_ok.all() or orig_ok.all():
        basis = "dealer" if dealer_ok.all() else "original"
        results.append(CheckResult("inventory.days_in_stock", "warn", 0,
                                   f"age basis undeclared; data consistent with '{basis}'"))
    else:  # undeclared and not consistent with a single basis
        okv = dealer_ok if dealer_ok.sum() >= orig_ok.sum() else orig_ok
        results.append(_res("inventory.days_in_stock", both[~okv][
            ["snapshot_date", "unit_id", "dealer_id", "days_in_stock", "start", "first_in"]],
            "age basis undeclared and days_in_stock not consistent with a single basis"))

    if at_dealer:
        ok = age_ok(both.start, both.start_type, both.days_at_dealer)
        results.append(_res("inventory.days_at_dealer", both[~ok][
            ["snapshot_date", "unit_id", "dealer_id", "days_at_dealer", "start"]],
            "days_at_dealer must count from arrival at the current dealer (restarts on transfer)"))
    else:
        results.append(CheckResult("inventory.days_at_dealer", "fail", len(snap),
                                   "inventory_snapshot has no days_at_dealer column (ruling C0.3)"))
    results.append(check_transfer_holding(mv, max_same_day))

    fp = both.merge(ws[["unit_id", "floorplan_expiry_on"]], on="unit_id", how="left",
                    suffixes=("", "_ship"))
    mism = ~((fp.floorplan_expiry_on.isna() & fp.floorplan_expiry_on_ship.isna())
             | (fp.floorplan_expiry_on == fp.floorplan_expiry_on_ship))
    results.append(_res("inventory.snapshot_floorplan_matches_shipment", fp[mism][
        ["snapshot_date", "unit_id", "floorplan_expiry_on", "floorplan_expiry_on_ship"]],
        "snapshot floorplan expiry differs from shipment"))

    results.extend(check_ledger_reconciliation(t))
    return results


def check_transfer_holding(mv: pd.DataFrame, limit=MAX_SAME_DAY_TRANSFER_SALES) -> CheckResult:
    """A transfer may fill a waiting order, but a market where most do is not realistic (C0.3)."""
    m = ordered_movements(mv)
    sold = m[(m.event_type == "retail") & (m._prev_type == "transfer")]
    arrived = m[m.event_type == "transfer"].groupby("unit_id").event_date.max()
    same_day = sold[sold.event_date == sold.unit_id.map(arrived)] if len(sold) else sold
    too_many = len(same_day) > limit * len(sold)
    return _res("inventory.transfer_holding_period", same_day if too_many else same_day.iloc[:0],
                f"{len(same_day)} of {len(sold)} units retailed after a transfer were sold on the "
                f"transfer day (limit {limit:.0%})")


def expand_intervals(iv: pd.DataFrame, S: np.ndarray) -> pd.DataFrame:
    """One row per (snapshot date, unit) the unit is in stock at end of that date."""
    start = iv.start.values.astype("datetime64[ns]")
    end = iv.end.fillna(pd.Timestamp.max.normalize()).values.astype("datetime64[ns]")
    lo, hi = np.searchsorted(S, start, "left"), np.searchsorted(S, end, "left")
    n = np.maximum(hi - lo, 0)
    rep = np.repeat(np.arange(len(iv)), n)
    offs = np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)
    src = iv.iloc[rep].reset_index(drop=True)
    return pd.DataFrame({"snapshot_date": S[np.repeat(lo, n) + offs], "unit_id": src.unit_id,
                         "dealer_id": src.dealer_id, "start": src.start, "start_type": src.start_type,
                         "first_in": src.first_in, "first_in_type": src.first_in_type})


def signed_movements(t: dict) -> pd.DataFrame:
    """+1 for unit entering a dealer's stock, -1 for leaving, with product and event type."""
    mv = t["inventory_movement"].merge(t["equipment_unit"][["unit_id", "product_id"]],
                                       on="unit_id", how="left")
    inn = mv[mv.to_dealer_id.notna()].assign(dealer_id=lambda d: d.to_dealer_id, delta=1)
    out = mv[mv.from_dealer_id.notna()].assign(dealer_id=lambda d: d.from_dealer_id, delta=-1)
    return pd.concat([inn, out])[["dealer_id", "product_id", "event_date", "event_type", "delta"]]


def stock_level(t: dict, as_of) -> pd.Series:
    """Units in stock per (dealer_id, product_id) at end of as_of, from movements only."""
    sm = signed_movements(t)
    lv = sm[sm.event_date <= pd.Timestamp(as_of)].groupby(["dealer_id", "product_id"]).delta.sum()
    return lv[lv != 0]


def period_ledger(t: dict, dealer_id: str, product_id: str, after, through) -> dict:
    """Ledger for (after, through]: opening + receipts - retail + transfers_in - transfers_out
    + adjustments = closing, all derived from movements."""
    sm = signed_movements(t)
    sm = sm[(sm.dealer_id == dealer_id) & (sm.product_id == product_id)]
    a, b = pd.Timestamp(after), pd.Timestamp(through)
    p = sm[(sm.event_date > a) & (sm.event_date <= b)]
    led = {
        "opening": int(sm[sm.event_date <= a].delta.sum()),
        "receipts": int(p[p.event_type.isin(["receipt", "opening"])].delta.sum()),
        "retail": int(-p[p.event_type == "retail"].delta.sum()),
        "transfers_in": int(p[(p.event_type == "transfer") & (p.delta > 0)].delta.sum()),
        "transfers_out": int(-p[(p.event_type == "transfer") & (p.delta < 0)].delta.sum()),
        "adjustments": int(p[p.event_type == "adjustment"].delta.sum()),
    }
    led["closing"] = int(sm[sm.event_date <= b].delta.sum())
    return led


def in_period_wholesale_usd(t: dict, start, end):
    """Reference value for manufacturer wholesale revenue: invoices received in [start, end].
    Historical receipts predate history, so no reporting period may include them."""
    t = normalize(t)
    ws = t["wholesale_shipment"][~historical_receipts(t)]
    return ws[ws.received_on.between(pd.Timestamp(start), pd.Timestamp(end))].invoice_usd.sum()


def check_ledger_reconciliation(t: dict) -> list[CheckResult]:
    snap = t["inventory_snapshot"]
    sm = signed_movements(t)
    lv = sm.groupby(["dealer_id", "product_id", "event_date"], as_index=False).delta.sum() \
           .sort_values(["dealer_id", "product_id", "event_date"])
    lv["level"] = lv.groupby(["dealer_id", "product_id"]).delta.cumsum()
    results = [_res("inventory.non_negative_ledger", lv[lv.level < 0],
                    "dealer x product stock negative after a day's movements")]

    S = np.sort(snap.snapshot_date.unique()).astype("datetime64[ns]")
    # Expected nonzero ledger level per (dealer, product, snapshot date), compared both ways.
    lv["next"] = lv.groupby(["dealer_id", "product_id"]).event_date.shift(-1)
    seg = lv[lv.level != 0]
    lo = np.searchsorted(S, seg.event_date.values.astype("datetime64[ns]"), "left")
    hi = np.searchsorted(S, seg.next.fillna(pd.Timestamp.max.normalize()).values
                         .astype("datetime64[ns]"), "left")
    n = np.maximum(hi - lo, 0)
    rep = np.repeat(np.arange(len(seg)), n)
    offs = np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)
    src = seg.iloc[rep].reset_index(drop=True)
    exp = pd.DataFrame({"dealer_id": src.dealer_id, "product_id": src.product_id,
                        "snapshot_date": S[np.repeat(lo, n) + offs], "level": src.level})
    cnt = snap.groupby(["dealer_id", "product_id", "snapshot_date"], as_index=False).size()
    j = cnt.merge(exp, on=["dealer_id", "product_id", "snapshot_date"], how="outer")
    j[["size", "level"]] = j[["size", "level"]].fillna(0).astype(int)
    results.append(_res("inventory.ledger_matches_snapshot_counts", j[j["size"] != j.level],
                        "snapshot count per dealer x product != opening + receipts - retail "
                        "+ net transfers + adjustments"))
    daily = sm.groupby("event_date").delta.sum().sort_index().cumsum()
    idx = np.searchsorted(daily.index.values.astype("datetime64[ns]"), S, "right") - 1
    total_exp = np.where(idx >= 0, daily.values[np.maximum(idx, 0)], 0)
    total_obs = snap.groupby("snapshot_date").size().reindex(S).values
    bad = pd.DataFrame({"snapshot_date": S, "observed": total_obs, "expected": total_exp})
    results.append(_res("inventory.ledger_matches_snapshot_totals", bad[bad.observed != bad.expected],
                        "total snapshot units != total movement ledger"))
    return results


# ----------------------------------------------------------------------------- CRM

def check_crm(t: dict) -> list[CheckResult]:
    opp, ev, rs = t["crm_opportunity"], t["crm_stage_event"], t["retail_sale"]
    results = []
    e = ev.sort_values(["opportunity_id", "sequence", "stage_event_id"], kind="mergesort").copy()
    e["rank"] = e.stage.map(STAGE_RANK)
    g = e.groupby("opportunity_id", sort=False)
    e["pos"] = g.cumcount() + 1
    e["prev_date"], e["prev_rank"] = g.event_date.shift(1), g["rank"].shift(1)
    e = e.merge(opp[["opportunity_id", "created_on"]], on="opportunity_id", how="left")
    conds = [e.sequence != e.pos, e.event_date < e.prev_date,
             e.prev_rank.notna() & (e["rank"] <= e.prev_rank),
             (e.pos == 1) & (e.event_date < e.created_on)]
    reasons = ["sequence not 1..n contiguous", "event_date decreases",
               "stage not strictly progressing (regression, repeat, second terminal or event after "
               "terminal)", "first event before opportunity created_on"]
    mask = np.logical_or.reduce(conds)
    bad = e[mask].assign(reason=np.select([c[mask] for c in conds], reasons, ""))
    results.append(_res("crm.stage_chronology",
                        bad[["opportunity_id", "stage_event_id", "sequence", "event_date", "stage",
                             "reason"]], "CRM stage transitions must be monotonic"))
    results.append(_res("crm.opportunity_has_events", opp[~opp.opportunity_id.isin(ev.opportunity_id)],
                        "opportunity without stage events"))

    last = e.sort_values(["opportunity_id", "pos"]).groupby("opportunity_id").tail(1)
    term = last[last.stage.isin(["won", "lost"])][["opportunity_id", "stage", "event_date"]]
    s = rs[rs.opportunity_id.notna()].merge(term, on="opportunity_id", how="left") \
        .merge(opp[["opportunity_id", "customer_id", "dealer_id", "product_id"]]
               .rename(columns=lambda c: c if c == "opportunity_id" else f"{c}_opp"),
               on="opportunity_id", how="left") \
        .merge(t["equipment_unit"][["unit_id", "product_id"]], on="unit_id", how="left")
    bad = s[(s.stage != "won") | (s.sale_date < s.event_date) | (s.customer_id != s.customer_id_opp)
            | (s.dealer_id != s.dealer_id_opp) | (s.product_id != s.product_id_opp)]
    results.append(_res("crm.sale_links_won_opportunity",
                        bad[["sale_id", "opportunity_id", "stage", "event_date", "sale_date"]],
                        "linked opportunity must be won on/before sale with same customer, "
                        "dealer and product"))
    multi = rs[rs.opportunity_id.notna() & rs.opportunity_id.duplicated(keep=False)]
    results.append(_res("crm.one_sale_per_opportunity", multi, "opportunity linked to several sales",
                        status_if_bad="warn"))
    won = term[(term.stage == "won") & ~term.opportunity_id.isin(rs.opportunity_id)]
    results.append(_res("crm.won_without_sale", won, "won opportunity has no linked retail sale",
                        status_if_bad="warn"))
    return results


# ------------------------------------------------------------------------- targets

def check_horizon_coverage(tg: pd.DataFrame, end, horizon_months) -> CheckResult:
    name = "targets.horizon_coverage"
    key = ["dealer_id", "product_family"]
    last = pd.Timestamp(end).to_period("M").to_timestamp()
    active = tg[tg.month == last][key].drop_duplicates()
    if active.empty:
        return CheckResult(name, "skip", 0, f"no targets in the last observed month {last.date()}")
    need = active.merge(pd.DataFrame({"month": horizon_month_starts(end, horizon_months)}), how="cross")
    m = need.merge(tg[key + ["month"]], how="left", indicator=True)
    return _res(name, m[m._merge == "left_only"].drop(columns="_merge"),
                f"dealer x family without a target in each of the {horizon_months} months after {last.date()}")


def check_targets(t: dict, end=HISTORY_END, horizon_months=FORECAST_HORIZON_MONTHS) -> list[CheckResult]:
    tg = t["sales_target"]
    results = [
        _res("targets.month_is_first_day", tg[tg.month.dt.day != 1], "month must be first of month"),
        _res("targets.planned_before_period", tg[tg.planned_on >= tg.month],
             "target must be planned strictly before its month"),
        check_horizon_coverage(tg, end, horizon_months),
    ]
    s = t["retail_sale"].merge(t["equipment_unit"][["unit_id", "product_id"]], on="unit_id") \
                        .merge(t["product"][["product_id", "product_family"]], on="product_id")
    s["month"] = s.sale_date.dt.to_period("M").dt.to_timestamp()
    keys = s[["dealer_id", "product_family", "month"]].drop_duplicates()
    m = keys.merge(tg[["dealer_id", "product_family", "month"]], how="left", indicator=True)
    results.append(_res("targets.coverage_of_sales", m[m._merge == "left_only"].drop(columns="_merge"),
                        "dealer x family x month with retail sales but no target row "
                        "(attainment undefined)", status_if_bad="warn"))
    return results


def check_readiness_extensions(t: dict) -> list[CheckResult]:
    """G-01/G-05/G-06/G-09/G-15/G-17 independent lifecycle checks.

    Optional tables stay optional for old snapshots. If a table or compatibility column
    is present, however, its declared temporal and monetary rules are fail closed.
    """
    results = []

    if "product" in t and "launched_on" in t["product"].columns:
        launch = t["product"].set_index("product_id").launched_on
        unit = t["equipment_unit"][["unit_id", "product_id", "manufactured_on"]].copy()
        legacy_or_predated = unit[pd.to_datetime(unit.manufactured_on) <
                                  pd.to_datetime(unit.product_id.map(launch))]
        results.append(_res("launch.legacy_units_predating_product",
                            legacy_or_predated,
                            "historical units predating product launch; feature builders must exclude them",
                            status_if_bad="warn"))

        if "wholesale_shipment" in t:
            ws = t["wholesale_shipment"].merge(t["equipment_unit"][["unit_id", "product_id"]], on="unit_id")
            bad = ws[pd.to_datetime(ws.shipped_on) < pd.to_datetime(ws.product_id.map(launch))]
            results.append(_res("launch.shipment_before_product", bad,
                                "shipment cannot precede product launch"))
        if "retail_sale" in t:
            rs = t["retail_sale"].merge(t["equipment_unit"][["unit_id", "product_id"]], on="unit_id")
            bad = rs[pd.to_datetime(rs.sale_date) < pd.to_datetime(rs.product_id.map(launch))]
            results.append(_res("launch.retail_before_product", bad,
                                "retail sale cannot precede product launch"))
        if "crm_opportunity" in t:
            opp = t["crm_opportunity"]
            quoted = opp.quoted_product_id if "quoted_product_id" in opp else opp.product_id
            bad = opp[pd.to_datetime(opp.created_on) < pd.to_datetime(quoted.map(launch))]
            results.append(_res("launch.quote_before_product", bad,
                                "quoted opportunity cannot precede product launch"))

    if "crm_activity" in t:
        a = t["crm_activity"]
        bad = a[(a.outcome_status == "available") & a.outcome.isna()]
        results.append(_res("crm.activity_available_outcome", bad,
                            "available outcome must have an outcome value"))
        bad = a[(a.outcome_status != "available") & a.outcome.notna()]
        results.append(_res("crm.activity_missing_outcome", bad,
                            "missing/not-applicable/unknown outcome must have no value"))

    if "crm_close_estimate" in t:
        c = t["crm_close_estimate"]
        dup = c[c.duplicated(["opportunity_id", "effective_date"], keep=False)]
        results.append(_res("crm.close_estimate_unique_revision", dup,
                            "one close estimate per opportunity and effective date"))
        bad = c[c.expected_close_on.notna() & (c.expected_close_on < c.effective_date)]
        results.append(_res("crm.close_estimate_date", bad,
                            "expected_close_on cannot precede effective_date"))
        if "crm_opportunity" in t:
            co = c.merge(t["crm_opportunity"][["opportunity_id", "created_on"]],
                         on="opportunity_id", how="left")
            bad = co[co.effective_date < co.created_on]
            results.append(_res("crm.close_estimate_after_created", bad,
                                "close estimate cannot predate opportunity creation"))

    opp = t["crm_opportunity"]
    if "quoted_product_id" in opp:
        bad = opp[opp.quoted_product_id.notna() & ~opp.quoted_product_id.isin(t["product"].product_id)]
        results.append(_res("crm.quoted_product_known", bad,
                            "quoted_product_id must resolve to product"))

    rs = t["retail_sale"]
    finance_cols = {"finance_offer_id", "finance_rate_pct", "finance_term_months",
                    "finance_down_payment_usd", "finance_effective_on"}
    if finance_cols & set(rs.columns):
        if "finance_offer_id" in rs:
            bad = rs[rs.finance_offer_id.notna() & ~rs.finance_offer_id.isin(
                t["financing_offer"].offer_id if "financing_offer" in t else [])]
            results.append(_res("financing.executed_offer_known", bad,
                                "executed retail sale must reference a known financing offer"))
        if "finance_flag" in rs:
            bad = rs[~rs.finance_flag & (
                rs.get("finance_rate_pct", pd.Series(pd.NA, index=rs.index)).notna() |
                rs.get("finance_term_months", pd.Series(pd.NA, index=rs.index)).notna() |
                rs.get("finance_down_payment_usd", pd.Series(pd.NA, index=rs.index)).notna())]
            results.append(_res("financing.cash_sale_has_no_terms", bad,
                                "cash sales must not carry executed financing terms"))

    if "financing_offer" in t:
        fo = t["financing_offer"]
        bad = fo[fo.expires_on.notna() & (fo.expires_on < fo.effective_on)]
        results.append(_res("financing.offer_effective_window", bad,
                            "offer expiry cannot precede offer effectivity"))
        bad = fo[fo.term_months <= 0]
        results.append(_res("financing.offer_positive_term", bad,
                            "offer term months must be positive"))

    if "product_cost" in t:
        pc = t["product_cost"]
        bad = pc[pc.manufacturer_cost_usd.isna() & pc.dealer_cost_usd.isna()]
        results.append(_res("cost.product_cost_measure", bad,
                            "product_cost needs at least one of manufacturer or dealer cost"))

    if "dealer_cost_assumption" in t:
        dc = t["dealer_cost_assumption"]
        bad = dc[dc.effective_end.notna() & (dc.effective_end < dc.effective_start)]
        results.append(_res("cost.assumption_effective_window", bad,
                            "cost assumption end cannot precede its start"))

    if "allocation_window" in t:
        aw = t["allocation_window"]
        bad = aw[(aw.window_end < aw.window_start) | (aw.planned_on > aw.window_start)]
        results.append(_res("allocation.window_order", bad,
                            "allocation plan must be dated before and cover a valid window"))

    if "dealer_order" in t:
        do = t["dealer_order"]
        bad = do[(do.filled_quantity + do.cancelled_quantity > do.quantity)]
        results.append(_res("allocation.order_fulfillment_total", bad,
                            "filled plus cancelled quantity cannot exceed order quantity"))
        bad = do[(do.status == "filled") & (do.filled_quantity != do.quantity)]
        results.append(_res("allocation.filled_order_quantity", bad,
                            "filled status requires full filled quantity"))
        bad = do[(do.status == "cancelled") & (do.cancelled_quantity != do.quantity)]
        results.append(_res("allocation.cancelled_order_quantity", bad,
                            "cancelled status requires full cancelled quantity"))
        bad = do[(do.filled_quantity > 0) & do.filled_on.isna()]
        results.append(_res("allocation.partial_filled_date", bad,
                            "a partial or full fulfillment must have filled_on"))

    return results


def check_data_contract_v2(t: dict, manifest_schema_version: str | None = None) -> list[CheckResult]:
    """Fail closed for a declared or explicitly requested data-contract-v2 candidate."""
    results = []
    if manifest_schema_version != "data-contract-v2":
        results.append(CheckResult("readiness.v2.schema_version", "fail", 1,
                                   "manifest schema_version must be data-contract-v2"))
        return results

    mandatory_tables = (
        "crm_activity", "crm_close_estimate", "financing_offer", "product_cost",
        "dealer_cost_assumption", "allocation_window", "dealer_order",
    )
    for name in mandatory_tables:
        df = t.get(name)
        n = 0 if df is None else len(df)
        results.append(CheckResult(f"readiness.v2.table.{name}",
                                   "pass" if n > 0 else "fail",
                                   0 if n > 0 else 1,
                                   f"{n} meaningful rows" if n > 0 else "mandatory table missing or empty"))

    for table, field in (
        ("crm_activity", "activity_type"), ("crm_close_estimate", "expected_close_on"),
        ("financing_offer", "annual_rate_pct"), ("product_cost", "manufacturer_cost_usd"),
        ("product_cost", "dealer_cost_usd"),
        ("dealer_cost_assumption", "amount_usd"), ("allocation_window", "planned_units"),
        ("dealer_order", "quantity"),
    ):
        df = t.get(table)
        populated = 0 if df is None or field not in df.columns else int(df[field].notna().sum())
        results.append(CheckResult(f"readiness.v2.field.{table}.{field}",
                                   "pass" if populated > 0 else "fail",
                                   0 if populated > 0 else 1,
                                   f"{populated} populated values"))

    opp = t.get("crm_opportunity")
    quoted = 0 if opp is None or "quoted_product_id" not in opp.columns else int(opp["quoted_product_id"].notna().sum())
    results.append(CheckResult("readiness.v2.field.crm_opportunity.quoted_product_id",
                               "pass" if quoted > 0 else "fail", 0 if quoted > 0 else 1,
                               f"{quoted} populated quoted products"))

    rs = t.get("retail_sale")
    finance_terms = 0
    if rs is not None:
        cols = [c for c in ("finance_offer_id", "finance_rate_pct", "finance_term_months",
                            "finance_down_payment_usd", "finance_effective_on") if c in rs.columns]
        if cols:
            finance_terms = int(rs[cols].notna().any(axis=1).sum())
    results.append(CheckResult("readiness.v2.field.retail_sale.financing_terms",
                               "pass" if finance_terms > 0 else "fail", 0 if finance_terms > 0 else 1,
                               f"{finance_terms} sales with executed financing terms"))

    product = t.get("product")
    launches = 0 if product is None or "launched_on" not in product.columns else int(product["launched_on"].notna().sum())
    results.append(CheckResult("readiness.v2.field.product.launched_on",
                               "pass" if launches > 0 else "fail", 0 if launches > 0 else 1,
                               f"{launches} known launch dates"))
    return results


def check_market(t: dict) -> list[CheckResult]:
    if "market_observation" not in t:
        return [CheckResult("market.availability", "skip", 0, "market_observation absent")]
    mo = t["market_observation"]
    return [
        _res("market.period_order", mo[mo.period_end < mo.period_start], "period_end < period_start"),
        _res("market.available_after_period", mo[mo.available_on.notna() & (mo.available_on < mo.period_end)],
             "observation available before its period ended"),
        _res("market.availability_known", mo[mo.available_on.isna()],
             "available_on null: excluded from strict point-in-time features", status_if_bad="warn"),
    ]


# -------------------------------------------------------------------------- runner

def run_all(tables: dict, history_start=HISTORY_START, history_end=HISTORY_END,
            age_basis: str | None = None, horizon_months=FORECAST_HORIZON_MONTHS,
            max_same_day_transfer_share=MAX_SAME_DAY_TRANSFER_SALES,
            strict_v2: bool = False, manifest_schema_version: str | None = None) -> list[CheckResult]:
    """`max_same_day_transfer_share` is for the validator's operator; never read it from the data."""
    if horizon_months < FORECAST_HORIZON_MONTHS:  # a producer may lengthen the horizon, never shorten it
        bad = CheckResult("targets.horizon_declared", "fail", 1,
                          f"declared horizon {horizon_months} months is below the contract's "
                          f"{FORECAST_HORIZON_MONTHS}; checked with {FORECAST_HORIZON_MONTHS}")
        horizon_months = FORECAST_HORIZON_MONTHS
    else:
        bad = None
    results = check_schema(tables)
    if not structurally_valid(results):
        if strict_v2:
            results.extend(check_data_contract_v2(tables, manifest_schema_version))
        results.append(CheckResult("domain_checks", "skip", 0,
                                   "skipped: structural schema failures (fail closed)"))
        return results
    if bad:
        results.append(bad)
    if strict_v2:
        results.extend(check_data_contract_v2(tables, manifest_schema_version))
    t = normalize(tables)
    steps = [("dates", lambda: check_date_ranges(t, history_start, history_end, horizon_months)),
             ("lifecycle", lambda: check_lifecycle(t)),
             ("inventory", lambda: check_inventory(t, age_basis, history_start, max_same_day_transfer_share)),
             ("crm", lambda: check_crm(t)),
             ("readiness", lambda: check_readiness_extensions(t)),
             ("targets", lambda: check_targets(t, history_end, horizon_months)),
             ("market", lambda: check_market(t))]
    for name, fn in steps:
        try:
            results.extend(fn())
        except Exception as exc:  # fail closed instead of crashing on malformed data
            results.append(CheckResult(f"{name}.error", "fail", 1, f"{type(exc).__name__}: {exc}"))
    return results


def failed(results: list[CheckResult]) -> list[CheckResult]:
    return [r for r in results if r.status == "fail"]
