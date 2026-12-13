"""Hand-calculated stock ledger for the fixture story (see conftest docstring)."""
from validation.checks import normalize, period_ledger, stock_level


def test_stock_levels_match_hand_calculation(tables):
    t = normalize(tables)
    assert stock_level(t, "2022-01-13").to_dict() == {("D2", "P2"): 1}
    assert stock_level(t, "2022-02-13").to_dict() == {("D1", "P1"): 2, ("D2", "P2"): 1}
    # U3 sold and U5 transferred: D2 P2 drops to zero and disappears
    assert stock_level(t, "2022-02-20").to_dict() == {("D1", "P1"): 1, ("D2", "P1"): 1}


def test_period_ledger_identity_hand_calculated(tables):
    t = normalize(tables)
    # D1 P1 over (2022-01-30, 2022-02-27]: 3 on hand (U1, U2, U5), U1 retailed, U5 transferred out
    led = period_ledger(t, "D1", "P1", "2022-01-30", "2022-02-27")
    assert led == {"opening": 3, "receipts": 0, "retail": 1, "transfers_in": 0, "transfers_out": 1,
                   "adjustments": 0, "closing": 1}
    assert led["opening"] + led["receipts"] - led["retail"] + led["transfers_in"] \
        - led["transfers_out"] + led["adjustments"] == led["closing"]
    assert period_ledger(t, "D2", "P1", "2022-01-30", "2022-02-27") == {
        "opening": 0, "receipts": 0, "retail": 0, "transfers_in": 1, "transfers_out": 0,
        "adjustments": 0, "closing": 1}
    # January for D1 P1: three receipts from zero
    assert period_ledger(t, "D1", "P1", "2021-12-31", "2022-01-31")["receipts"] == 3
    # Opening stock counts as an inflow in the first period
    assert period_ledger(t, "D2", "P2", "2021-12-31", "2022-02-27") == {
        "opening": 0, "receipts": 1, "retail": 1, "transfers_in": 0, "transfers_out": 0,
        "adjustments": 0, "closing": 0}


def test_snapshot_counts_equal_ledger(tables):
    t = normalize(tables)
    snap = t["inventory_snapshot"]
    for day in snap.snapshot_date.unique():
        counts = snap[snap.snapshot_date == day].groupby(["dealer_id", "product_id"]).size().to_dict()
        assert counts == stock_level(t, day).to_dict()
