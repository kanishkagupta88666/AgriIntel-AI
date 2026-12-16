"""Deterministic commercial analytics: anomaly detection, trade optimisation, allocation review, scenarios. SYNTHETIC data.

Nothing here is learned. Parameters that are not observed in the data are ASSUMPTIONS from config/models.json.
"""
from math import isfinite
from numbers import Real

import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment

ANOMALY_Z = 3.5        # fixed a priori (the value of the first S7 rule); not tuned on the labelled injections
LEAD_TO_DEMAND_MONTHS = 2


def lead_anomalies(opportunity: pd.DataFrame, as_of, z_threshold: float = ANOMALY_Z, date_col: str = "created_on") -> pd.DataFrame:
    """Dealer-months whose lead count departs from the dealer's trailing-12-month share of that month's total.

    z = (observed - expected) / sqrt(phi * expected); phi is the month's robust cross-dealer dispersion, at least 1.
    Removing the month total removes seasonality and market-wide shocks. Only complete months up to `as_of` are used.
    """
    a = pd.Timestamp(as_of)
    d = opportunity[opportunity[date_col] <= a]
    m = d.groupby([d[date_col].dt.to_period("M"), "dealer_id"]).size().unstack(fill_value=0).sort_index()
    trailing = m.rolling(12, min_periods=12).sum().shift(1)
    share = trailing.div(trailing.sum(axis=1), axis=0)
    expected = share.mul(m.sum(axis=1), axis=0)
    resid2 = (m - expected) ** 2 / expected.where(expected > 0)
    phi = (resid2.median(axis=1) / 0.455).clip(lower=1.0)   # 0.455 = median of chi-square with 1 degree of freedom
    z = (m - expected) / np.sqrt(expected.mul(phi, axis=0))
    out = pd.DataFrame({"observed": m.stack(), "expected": expected.stack(), "z": z.stack()}).dropna().reset_index()
    out.columns = ["month", "dealer_id", "observed", "expected", "z"]
    out = out[out.z.abs() > z_threshold]
    return out.assign(direction=np.where(out.z > 0, "spike", "drop"), demand_month=out.month + LEAD_TO_DEMAND_MONTHS).reset_index(drop=True)


def score_anomalies(flags: list[tuple], truth: list[tuple], months: int, early: int = 3, late: int = 1) -> dict:
    """flags and truth: (dealer_id, pd.Period). A flag matches an injection for the same dealer `late`..`early` months before it."""
    matched, hit = set(), set()
    for i, (dealer, month) in enumerate(truth):
        for j, (d, f) in enumerate(flags):
            if d == dealer and late <= (month - f).n <= early:
                matched.add(j)
                hit.add(i)
    return {"injected": len(truth), "found": len(hit), "recall": len(hit) / len(truth), "flags": len(flags), "true_flags": len(matched),
            "precision": len(matched) / len(flags) if flags else None, "false_alerts_per_month": (len(flags) - len(matched)) / months}


def trade_candidates(stock: pd.DataFrame, need: pd.DataFrame, brands: set, unit_value: pd.DataFrame, assume: dict, rate_per_mile: dict) -> pd.DataFrame:
    """Voluntary dealer-to-dealer moves maximising expected benefit (an assignment problem).

    stock: unit_id, dealer_id, territory_id, product_family, brand, days_in_stock. need: dealer_id, product_family,
    forecast_units (next 3 months). A donor offers only aged units above its own forecast need; a receiver accepts at most
    its shortfall (forecast - stock), only brands it carries. benefit = (p_receiver - p_donor) x margin
    + p_receiver x carrying cost avoided - transport. p = forecast need / units competing for it, capped at 1.
    """
    out = []
    for fam, units, slots, w, miles in trade_problems(stock, need, brands, unit_value, assume, rate_per_mile):
        for i, j in zip(*linear_sum_assignment(w, maximize=True)):
            if w[i, j] > 0:
                u = units.iloc[i]
                out.append([u.unit_id, u.dealer_id, slots[j], fam, int(u.days_in_stock), float(miles[i, j]),
                            float(miles[i, j] * rate_per_mile[u.dealer_id]), float(w[i, j])])
    cols = ["unit_id", "from_dealer_id", "to_dealer_id", "product_family", "days_in_stock", "miles_assumed", "transport_usd", "expected_benefit_usd"]
    return pd.DataFrame(out, columns=cols).sort_values(["expected_benefit_usd", "unit_id"], ascending=[False, True]).reset_index(drop=True)


def trade_problems(stock, need, brands, unit_value, assume, rate_per_mile):
    """One (family, donor units, receiver slots, benefit >= 0, miles) problem per family; a zero benefit means "do not move"."""
    have = stock.groupby(["dealer_id", "product_family"]).size()
    n = need.set_index(["dealer_id", "product_family"]).forecast_units
    short = (n - have.reindex(n.index).fillna(0)).round().clip(lower=0)
    surplus = (have - n.reindex(have.index).fillna(0)).round().clip(lower=0)
    donors = stock[stock.days_in_stock > assume["aged_days"]].sort_values(["days_in_stock", "unit_id"], ascending=[False, True])
    donors = donors[donors.groupby(["dealer_id", "product_family"]).cumcount()
                    < donors.set_index(["dealer_id", "product_family"]).index.map(surplus.to_dict()).to_numpy()]
    donors = donors.join(unit_value.set_index("unit_id"), on="unit_id").reset_index(drop=True)
    terr = stock.drop_duplicates("dealer_id").set_index("dealer_id").territory_id.to_dict() | need.set_index("dealer_id").territory_id.to_dict()
    for fam, units in donors.groupby("product_family"):
        slots = [d for (d, f), k in short[short > 0].items() if f == fam for _ in range(int(k))]
        if not slots:
            continue
        units = units.reset_index(drop=True)
        benefit = np.full((len(units), len(slots)), -np.inf)
        miles = np.zeros_like(benefit)
        for i, u in units.iterrows():
            p_from = min(n.get((u.dealer_id, fam), 0) / have[(u.dealer_id, fam)], 1.0)
            for j, to in enumerate(slots):
                if to == u.dealer_id or (to, u.brand) not in brands:
                    continue
                miles[i, j] = assume["miles_same_territory"] if terr[to] == u.territory_id else assume["miles_cross_territory"]
                p_to = min(n[(to, fam)] / (have.get((to, fam), 0) + 1), 1.0)
                carry = u.dealer_cost_usd * assume["carrying_rate_annual"] * 0.25
                benefit[i, j] = (p_to - p_from) * u.margin_usd + p_to * carry - miles[i, j] * rate_per_mile[u.dealer_id]
        yield fam, units, slots, np.where(benefit > 0, benefit, 0.0), miles


def check_trades(trades: pd.DataFrame, stock: pd.DataFrame, need: pd.DataFrame, brands: set) -> dict:
    """Independent re-check of every constraint; all counts must be zero."""
    s = stock.set_index("unit_id")
    have = stock.groupby(["dealer_id", "product_family"]).size()
    n = need.set_index(["dealer_id", "product_family"]).forecast_units
    inflow = trades.groupby(["to_dealer_id", "product_family"]).size()
    outflow = trades.groupby(["from_dealer_id", "product_family"]).size()
    return {"moves": int(len(trades)),
            "unit_moved_twice": int(trades.unit_id.duplicated().sum()),
            "unit_not_held_by_donor": int(sum(s.dealer_id.get(u) != d for u, d in zip(trades.unit_id, trades.from_dealer_id))),
            "receiver_over_forecast_shortfall": int(sum(k > max(round(n.get(i, 0) - have.get(i, 0)), 0) for i, k in inflow.items())),
            "donor_left_below_forecast_need": int(sum(have.get(i, 0) - k < n.get(i, 0) - 0.5 for i, k in outflow.items())),
            "brand_not_carried": int(sum((d, s.brand[u]) not in brands for u, d in zip(trades.unit_id, trades.to_dealer_id))),
            "non_positive_benefit": int((trades.expected_benefit_usd <= 0).sum())}


def allocation_review(stock: pd.DataFrame, need: pd.DataFrame, planned: pd.DataFrame) -> pd.DataFrame:
    """Per dealer x family: stock + planned allocation against forecast retail units over the next 3 months."""
    r = need.set_index(["dealer_id", "product_family"])[["territory_id", "forecast_units"]].copy()
    r["stock_units"] = stock.groupby(["dealer_id", "product_family"]).size().reindex(r.index).fillna(0)
    r["planned_units"] = planned.set_index(["dealer_id", "product_family"]).planned_units.reindex(r.index).fillna(0)
    r["supply_units"] = r.stock_units + r.planned_units
    r["gap_units"] = r.supply_units - r.forecast_units
    r["flag"] = np.where(r.gap_units <= -1, "short", np.where((r.supply_units > 2 * r.forecast_units) & (r.gap_units >= 2), "surplus", "balanced"))
    return r.reset_index()


def scenario(base: pd.DataFrame, price_change_pct: float, rate_change_points: float, assume: dict) -> pd.DataFrame:
    """Price and financing what-if on forecast units. Elasticities are ASSUMPTIONS, not estimates from data.

    base: product_family, forecast_units, price_usd, cost_usd, finance_share, rate_pct, term_months, down_usd.
    """
    inputs = {"price_change_pct": price_change_pct, "rate_change_points": rate_change_points}
    for name, value in inputs.items():
        limit = assume["max_" + name]
        if isinstance(value, bool) or not isinstance(value, Real) or not -limit <= value <= limit or not isfinite(value):
            raise ValueError(f"{name} must be a finite number in [{-limit}, {limit}]")
    price_change_pct, rate_change_points = float(price_change_pct), float(rate_change_points)
    r = base.copy()
    price = r.price_usd * (1 + price_change_pct / 100)
    units = r.forecast_units * max(1 + assume["price_elasticity"] * price_change_pct / 100, 0)
    units = units * np.clip(1 + r.finance_share * assume["rate_elasticity_per_point"] * rate_change_points, 0, None)

    def payment(p, rate):
        i = np.clip(rate, 0, None) / 1200
        loan = np.clip(p - r.down_usd, 0, None)
        return np.where(i > 0, loan * i / (1 - (1 + i) ** -r.term_months), loan / r.term_months)

    return pd.DataFrame({"product_family": r.product_family,
                         "base_units": r.forecast_units, "scenario_units": units,
                         "base_revenue_usd": r.forecast_units * r.price_usd, "scenario_revenue_usd": units * price,
                         "base_gross_margin_usd": r.forecast_units * (r.price_usd - r.cost_usd), "scenario_gross_margin_usd": units * (price - r.cost_usd),
                         "base_monthly_payment_usd": payment(r.price_usd, r.rate_pct), "scenario_monthly_payment_usd": payment(price, r.rate_pct + rate_change_points)})
