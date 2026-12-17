"""G-10: future synthetic macro values must never reach historical features.

Fixture (invented): a synthetic macro table that, like the generator's, runs past the end of
history. Value v(month) = month number, so any leak is visible in the feature value.
"""
import pandas as pd
import pytest

from validation.leakage import (STATIC_TABLES, TEMPORAL_CLASS, TRUNCATION_SPEC,
                                check_tables_classified, check_truncation_invariance, truncate)


@pytest.fixture
def fixture_macro_tables():
    months = pd.date_range("2022-10-01", "2023-06-01", freq="MS")
    macro = pd.DataFrame({"month": months.date, "series_id": "synthetic_crop_price_index",
                          "value": [float(m.month) for m in months], "unit": "index",
                          "source_kind": "synthetic_scenario"})
    dealer = pd.DataFrame({"dealer_id": ["D1", "D2"], "opened_on": [pd.Timestamp("2000-01-01").date()] * 2})
    return {"synthetic_macro_scenario": macro, "dealer": dealer}


def last_observed_macro(t, as_of):
    """Clean: latest month whose value is available by as_of."""
    m = t["synthetic_macro_scenario"]
    m = m[pd.to_datetime(m["month"]) + pd.offsets.MonthEnd(0) <= pd.Timestamp(as_of)]
    v = m.sort_values("month")["value"].iloc[-1] if len(m) else float("nan")
    return t["dealer"][["dealer_id"]].assign(crop_index=v)


def macro_next_month(t, as_of):
    """Leaky: reads the scripted value for the month after as_of."""
    m = t["synthetic_macro_scenario"]
    nxt = (pd.Timestamp(as_of) + pd.offsets.MonthBegin(1)).date()
    v = m.loc[m["month"] == nxt, "value"]
    return t["dealer"][["dealer_id"]].assign(crop_index_next=v.iloc[0] if len(v) else float("nan"))


def macro_current_month_mid(t, as_of):
    """Leaky: uses the month containing as_of when as_of is not its month-end."""
    m = t["synthetic_macro_scenario"]
    cur = pd.Timestamp(as_of).to_period("M").start_time.date()
    v = m.loc[m["month"] == cur, "value"]
    return t["dealer"][["dealer_id"]].assign(crop_index_now=v.iloc[0] if len(v) else float("nan"))


def test_macro_rows_after_as_of_are_removed(fixture_macro_tables):
    out = truncate(fixture_macro_tables, "2023-01-31")["synthetic_macro_scenario"]
    assert pd.to_datetime(out["month"]).max() == pd.Timestamp("2023-01-01")
    assert len(out) == 4  # Oct, Nov, Dec 2022, Jan 2023


def test_month_not_visible_before_it_ends(fixture_macro_tables):
    out = truncate(fixture_macro_tables, "2023-01-15")["synthetic_macro_scenario"]
    assert pd.to_datetime(out["month"]).max() == pd.Timestamp("2022-12-01")


def test_scripted_future_beyond_history_end_never_visible(fixture_macro_tables):
    out = truncate(fixture_macro_tables, "2030-01-31", data_end="2023-02-28")["synthetic_macro_scenario"]
    assert pd.to_datetime(out["month"]).max() == pd.Timestamp("2023-02-01")


def test_clean_macro_feature_is_truncation_invariant(fixture_macro_tables):
    r = check_truncation_invariance(last_observed_macro, fixture_macro_tables, ["2022-12-31", "2023-03-31"], ["dealer_id"])
    assert r.status == "pass", r.message


@pytest.mark.parametrize("fn,col,as_of", [(macro_next_month, "crop_index_next", "2022-12-31"),
                                          (macro_current_month_mid, "crop_index_now", "2023-01-15")])
def test_leaky_macro_features_are_detected(fixture_macro_tables, fn, col, as_of):
    r = check_truncation_invariance(fn, fixture_macro_tables, [as_of], ["dealer_id"])
    assert r.status == "fail" and col in r.message


def test_every_build_table_is_classified():
    from validation.schema import TABLES
    assert check_tables_classified(TABLES).status == "pass"
    for name in TRUNCATION_SPEC:
        assert name in TEMPORAL_CLASS


def test_unclassified_dated_table_fails():
    r = check_tables_classified(["retail_sale", "new_unclassified_events"])
    assert r.status == "fail" and "new_unclassified_events" in r.message


def test_static_tables_are_not_time_bound():
    assert {"territory", "product_compatibility", "dealer_brand"} <= set(STATIC_TABLES)
    assert "product" not in set(STATIC_TABLES)
    assert not set(STATIC_TABLES) & set(TRUNCATION_SPEC)
