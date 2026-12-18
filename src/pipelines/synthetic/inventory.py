"""Inventory state derived from the movement ledger.

Dates are integer days since 1970-01-01. A unit is in a dealer's stock on day d
when its stock interval satisfies start <= d < end: a receipt on day d counts
as stock at the end of d, and a retail sale/adjustment/transfer-out on day d
removes it. Snapshots are taken at week-end (Sundays).
"""
import numpy as np
import pandas as pd

# Ordering of same-day events for one unit: arrivals, then transfers, then exits.
EVENT_RANK = {"opening": 0, "receipt": 0, "transfer": 1, "retail": 2, "adjustment": 2}


def week_end_dates(start: int, end: int) -> np.ndarray:
    """All Sundays in [start, end]. 1970-01-01 was a Thursday, so Sunday == 3 mod 7."""
    first = start + ((3 - start) % 7)
    return np.arange(first, end + 1, 7, dtype=np.int64)


def stock_intervals(movements: pd.DataFrame, open_end: int) -> pd.DataFrame:
    """One row per (unit, dealer) stay: [start, end). Open stays end at open_end."""
    m = movements.assign(_rank=movements["event_type"].map(EVENT_RANK))
    m = m.sort_values(["unit_id", "event_date", "_rank"], kind="stable")
    nxt = m.groupby("unit_id", sort=False)["event_date"].shift(-1)
    stays = m[m["to_dealer_id"].notna()]
    return pd.DataFrame({
        "unit_id": stays["unit_id"].to_numpy(),
        "dealer_id": stays["to_dealer_id"].to_numpy(),
        "start": stays["event_date"].to_numpy(np.int64),
        "end": nxt[stays.index].fillna(open_end).to_numpy(np.int64),
    })


def expand_snapshots(intervals: pd.DataFrame, weeks: np.ndarray) -> pd.DataFrame:
    """Vectorised expansion of stays into (snapshot_date, unit_id, dealer_id) rows."""
    lo = np.searchsorted(weeks, intervals["start"].to_numpy(), side="left")
    hi = np.searchsorted(weeks, intervals["end"].to_numpy(), side="left")
    n = np.maximum(hi - lo, 0)
    rep = np.repeat(np.arange(len(intervals)), n)
    offs = np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)
    out = pd.DataFrame({
        "snapshot_date": weeks[lo[rep] + offs],
        "unit_id": intervals["unit_id"].to_numpy()[rep],
        "dealer_id": intervals["dealer_id"].to_numpy()[rep],
    })
    if "since" in intervals:  # day the current dealer acquired the unit (drives days_at_dealer)
        out["since"] = intervals["since"].to_numpy()[rep]
    return out


def ledger_counts(movements: pd.DataFrame, unit_product: pd.Series, weeks: np.ndarray) -> pd.DataFrame:
    """Independent stock count per (dealer, product, week) from cumulative +1/-1 deltas.

    Used to reconcile against expand_snapshots: opening + receipts - retail
    - adjustments +/- transfers = closing stock.
    """
    ins = movements[movements["to_dealer_id"].notna()]
    outs = movements[movements["from_dealer_id"].notna()]
    deltas = pd.concat([
        pd.DataFrame({"dealer_id": ins["to_dealer_id"], "unit_id": ins["unit_id"], "event_date": ins["event_date"], "d": 1}),
        pd.DataFrame({"dealer_id": outs["from_dealer_id"], "unit_id": outs["unit_id"], "event_date": outs["event_date"], "d": -1}),
    ], ignore_index=True)
    deltas["product_id"] = deltas["unit_id"].map(unit_product)
    # Bucket each event into the first snapshot on/after it.
    deltas["wk"] = np.searchsorted(weeks, deltas["event_date"].to_numpy(), side="left")
    deltas = deltas[deltas["wk"] < len(weeks)]
    g = deltas.groupby(["dealer_id", "product_id", "wk"], sort=True)["d"].sum().unstack("wk", fill_value=0)
    g = g.reindex(columns=range(len(weeks)), fill_value=0).cumsum(axis=1)
    out = g.stack().rename("units").reset_index()
    out["snapshot_date"] = weeks[out["wk"].to_numpy()]
    return out[out["units"] != 0][["dealer_id", "product_id", "snapshot_date", "units"]]
