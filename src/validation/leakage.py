"""Point-in-time leakage checks for gold feature/label tables.

Conventions (see docs/ml/ML_METHODOLOGY.md):
- as_of is a month-end; features may use only information available at end of as_of.
- the outcome window is (as_of, end of month as_of + horizon], i.e. complete calendar months.
- partitions are assigned by where the whole outcome window falls; windows crossing a
  partition boundary are purged.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .checks import CheckResult, _res
from .schema import HISTORY_END


@dataclass(frozen=True)
class Partition:
    name: str
    start: str  # first day whose outcomes belong to this partition
    end: str  # last day


# Calendar-year partitions from docs/project/IMPLEMENTATION_PLAN.md (Temporal evaluation).
DEFAULT_PARTITIONS = (Partition("train", "2022-01-01", "2024-12-31"),
                      Partition("validation", "2025-01-01", "2025-12-31"),
                      Partition("test", "2026-01-01", HISTORY_END))

LABEL_PREFIXES = ("label_", "outcome_", "future_", "target_window_")

# Truncation rules: rows are visible at as_of if row_date <= as_of; mask_cols reveal later
# information about a visible row and are nulled when > as_of. Static tables are untouched.
TRUNCATION_SPEC = {
    "dealer": ("opened_on", ()), "customer": ("registered_on", ()),
    "equipment_unit": ("manufactured_on", ()),
    "fleet_ownership": ("start_date", ("end_date",)),
    "wholesale_shipment": ("shipped_on", ("received_on",)),
    "retail_sale": ("sale_date", ()), "inventory_movement": ("event_date", ()),
    "inventory_snapshot": ("snapshot_date", ()), "crm_opportunity": ("created_on", ()),
    "crm_stage_event": ("event_date", ()), "service_record": ("service_date", ()),
    "parts_transaction": ("transaction_date", ()), "sales_target": ("planned_on", ()),
    "market_observation": ("available_on", ()),  # null available_on => never visible
    # G-10: the generator writes scripted macro values to 2027-12. A month's value is treated as
    # available at that month's end (ASSUMPTION, consistent with the generator using month m's value
    # for month m's demand), and nothing after the end of history is ever visible.
    "synthetic_macro_scenario": ("month", ()),
    "upgrade_purchase": ("purchase_date", ()),
    "crm_activity": ("activity_date", ()),
    "crm_close_estimate": ("effective_date", ()),
    "financing_offer": ("effective_on", ()),
    "retail_sale": ("sale_date", ("finance_effective_on",)),
    "product": ("launched_on", ()),
    "product_cost": ("effective_date", ()),
    "dealer_cost_assumption": ("effective_start", ("effective_end",)),
    "allocation_window": ("planned_on", ()),
    "dealer_order": ("order_date", ("filled_on",)),
}

# Rows become visible at a time derived from a column, not at the column's own date.
AVAILABLE_AT = {"synthetic_macro_scenario": lambda d: pd.to_datetime(d["month"]) + pd.offsets.MonthEnd(0)}
# Tables whose later rows are scripted values rather than history: cut at the end of history as well.
SCRIPTED_TABLES = {"synthetic_macro_scenario": "month"}

# How each dated table enters a historical feature (README 10, DATA_QUALITY_AUDIT G-10):
#   observed            an event, visible from its own date
#   plan                a plan, visible from planned_on, even when it covers future months
#   scenario_observation a synthetic driver, visible after its period ends, never after history end
#   public_observation  visible from its verified release date; null release date => never visible
# Forecasts are model outputs: they belong to their origin and are never stored in these tables.
TEMPORAL_CLASS = {name: "observed" for name in TRUNCATION_SPEC}
TEMPORAL_CLASS |= {"sales_target": "plan", "synthetic_macro_scenario": "scenario_observation",
                   "market_observation": "public_observation",
                   "crm_activity": "observed", "crm_close_estimate": "observed",
                   "financing_offer": "plan", "retail_sale": "observed",
                   "product": "observed", "product_cost": "observed",
                   "dealer_cost_assumption": "assumption", "allocation_window": "plan",
                   "dealer_order": "observed"}
# Reference tables with no time dimension. ASSUMPTION: product and compatibility do not change
# over history (no launch dates exist, audit G-15).
STATIC_TABLES = ("territory", "dealer_brand", "product_compatibility")


def window_end(as_of, horizon_months: int) -> pd.Timestamp:
    return pd.Timestamp(as_of) + pd.offsets.MonthEnd(horizon_months)


def assign_split(as_of: pd.Series, horizon_months: int, partitions=DEFAULT_PARTITIONS,
                 data_end: str = HISTORY_END) -> pd.Series:
    """train/validation/test if the whole outcome window lies in one partition;
    'purged' if it crosses a boundary; 'unlabeled' if it ends after data_end;
    'inference' for as_of == data_end."""
    a = pd.to_datetime(as_of)
    w_start = a + pd.Timedelta(days=1)
    w_end = a + pd.offsets.MonthEnd(horizon_months)
    out = pd.Series("purged", index=a.index, dtype=object)
    for p in partitions:
        inside = (w_start >= pd.Timestamp(p.start)) & (w_end <= pd.Timestamp(p.end))
        out[inside] = p.name
    end = pd.Timestamp(data_end)
    out[w_end > end] = "unlabeled"
    out[a == end] = "inference"
    return out


def check_month_end_origins(df: pd.DataFrame, as_of_col: str = "as_of") -> CheckResult:
    a = pd.to_datetime(df[as_of_col])
    return _res("leakage.as_of_is_month_end", df[~a.dt.is_month_end], "as_of must be a month-end")


def check_label_windows(df: pd.DataFrame, horizon_months: int, label_col: str,
                        as_of_col: str = "as_of", data_end: str = HISTORY_END) -> list[CheckResult]:
    """Labels exist only when the full outcome window is observed; declared window columns,
    if present, must equal the convention."""
    a = pd.to_datetime(df[as_of_col])
    w_end = a + pd.offsets.MonthEnd(horizon_months)
    results = [check_month_end_origins(df, as_of_col)]
    incomplete = w_end > pd.Timestamp(data_end)
    results.append(_res("leakage.label_on_incomplete_window", df[incomplete & df[label_col].notna()],
                        "label present although outcome window extends past data end"))
    for col, expected in (("window_start", a + pd.Timedelta(days=1)), ("window_end", w_end)):
        if col in df:
            bad = df[pd.to_datetime(df[col]) != expected]
            results.append(_res(f"leakage.{col}_convention", bad,
                                f"{col} must follow (as_of, as_of + {horizon_months} months]"))
    return results


def check_split_assignment(df: pd.DataFrame, horizon_months: int, split_col: str = "split",
                           as_of_col: str = "as_of", partitions=DEFAULT_PARTITIONS,
                           data_end: str = HISTORY_END) -> CheckResult:
    expected = pd.Series(assign_split(df[as_of_col], horizon_months, partitions, data_end).to_numpy(), index=df.index)
    wrong = df[split_col].to_numpy() != expected.to_numpy()
    bad = df[wrong].assign(expected_split=expected.to_numpy()[wrong])
    return _res("leakage.split_purged_by_outcome_window", bad,
                "split must be determined by the full outcome window; crossing windows purged")


def check_feature_label_separation(feature_cols, label_cols) -> CheckResult:
    feature_cols, label_cols = list(feature_cols), list(label_cols)
    bad = sorted(set(feature_cols) & set(label_cols)) + \
        [c for c in feature_cols if c.startswith(LABEL_PREFIXES)]
    return _res("leakage.feature_label_separation", len(bad),
                f"label/outcome columns used as features: {sorted(set(bad))}")


def check_tables_classified(table_names) -> CheckResult:
    """Every table must be time-bound (TRUNCATION_SPEC) or declared static, so a new dated
    table cannot reach features untruncated (the G-10 failure mode)."""
    bad = sorted(set(table_names) - set(TRUNCATION_SPEC) - set(STATIC_TABLES))
    return _res("leakage.tables_classified", len(bad), f"tables with no availability rule: {bad}")


def truncate(tables: dict, as_of, spec: dict = TRUNCATION_SPEC, data_end: str = HISTORY_END) -> dict:
    """Tables as they would have looked at end of as_of. Unknown tables are refused rather than
    passed through: classify them in TRUNCATION_SPEC or STATIC_TABLES first."""
    a = pd.Timestamp(as_of)
    unknown = set(tables) - set(spec) - set(STATIC_TABLES)
    if unknown:
        raise KeyError(f"no availability rule for {sorted(unknown)}; see check_tables_classified")
    out = {}
    for name, df in tables.items():
        if name not in spec:
            out[name] = df
            continue
        row_col, mask_cols = spec[name]
        if row_col not in df.columns:
            # Backward compatibility: v1 snapshots without a launch/availability column remain
            # readable and retain their historical rows. A v2 producer with the column must use it.
            out[name] = df.copy()
            continue
        visible = (AVAILABLE_AT[name](df) if name in AVAILABLE_AT else pd.to_datetime(df[row_col])) <= a
        if name in SCRIPTED_TABLES:
            visible &= pd.to_datetime(df[SCRIPTED_TABLES[name]]) <= pd.Timestamp(data_end)
        d = df[visible.to_numpy()].copy()
        for c in mask_cols:
            if c in d.columns:
                d.loc[pd.to_datetime(d[c]) > a, c] = pd.NaT
        out[name] = d
    return out


def check_truncation_invariance(build_fn, tables: dict, as_of_dates, key_cols,
                                rtol: float = 1e-9) -> CheckResult:
    """build_fn(tables, as_of) -> features at as_of. Recomputing from tables truncated at
    as_of must give identical features; any difference means future information was used."""
    diffs = []
    for as_of in as_of_dates:
        full = build_fn(tables, as_of).sort_values(key_cols).reset_index(drop=True)
        past = build_fn(truncate(tables, as_of), as_of).sort_values(key_cols).reset_index(drop=True)
        m = full.merge(past, on=key_cols, how="outer", suffixes=("_full", "_past"), indicator=True)
        missing = m[m._merge != "both"]
        for _, row in missing.iterrows():
            diffs.append({"as_of": str(pd.Timestamp(as_of).date()), "key": str(row[key_cols].tolist()),
                          "column": "<row presence>", "full": row._merge, "past": None})
        both = m[m._merge == "both"]
        for c in [c for c in full.columns if c not in key_cols]:
            x, y = both[f"{c}_full"], both[f"{c}_past"]
            if pd.api.types.is_numeric_dtype(x) and pd.api.types.is_numeric_dtype(y):
                same = np.isclose(x.astype(float), y.astype(float), rtol=rtol, equal_nan=True)
            else:
                same = (x == y) | (x.isna() & y.isna())
            for i in np.flatnonzero(~np.asarray(same)):
                diffs.append({"as_of": str(pd.Timestamp(as_of).date()),
                              "key": str(both.iloc[i][key_cols].tolist()), "column": c,
                              "full": x.iloc[i], "past": y.iloc[i]})
    bad = pd.DataFrame(diffs)
    cols = sorted(set(bad.column)) if len(bad) else []
    return _res("leakage.truncation_invariance", bad,
                f"features change when future rows are removed: {cols}")


def check_targets_known_at_origin(dealer_rows: pd.DataFrame, sales_target: pd.DataFrame,
                                  horizon_months: int = 3, as_of_col: str = "as_of") -> CheckResult:
    """Every target month in each row's outcome window must have been planned on/before as_of,
    otherwise the label definition itself was unknown at prediction time."""
    tg = sales_target.assign(month=pd.to_datetime(sales_target.month),
                             planned_on=pd.to_datetime(sales_target.planned_on))
    rows = dealer_rows[["dealer_id", as_of_col]].drop_duplicates().copy()
    rows["_a"] = pd.to_datetime(rows[as_of_col])
    j = rows.merge(tg[["dealer_id", "month", "planned_on"]], on="dealer_id")
    in_window = (j.month > j._a) & (j.month <= j._a + pd.offsets.MonthEnd(horizon_months))
    bad = j[in_window & (j.planned_on > j._a)].drop(columns="_a")
    return _res("leakage.targets_known_at_origin", bad,
                "target planned after the prediction origin")
