"""Point-in-time features and labels (ML_METHODOLOGY section 1 and 2)."""
import numpy as np
import pandas as pd
import pytest

from models import features
from tests.ml import fixture_tables
from validation import leakage

AS_OF = pd.Timestamp("2023-12-31")


@pytest.fixture(scope="module")
def t():
    return fixture_tables.tables()


def row(df, dealer):
    return df[df.dealer_id == dealer].iloc[0]


def test_features_match_hand_calculation(t):
    f = features.build_features(t, AS_OF)
    d0 = row(f, "D0000")
    assert d0.rev_1m == 100 and d0.rev_3m == 300 and d0.rev_6m == 600 and d0.rev_12m == 1200
    assert d0.units_3m == 3 and d0.units_12m == 12
    assert d0.rev_3m_last_year == 300 and d0.yoy_3m == pytest.approx(0.0)
    assert d0.rev_next3_last_year == 300                      # seasonal-naive forecast: Jan-Mar 2023
    assert d0.target_next3m == 300 and d0.attain_3m == pytest.approx(1.0) and d0.attain_12m == pytest.approx(1.0)
    assert d0.seasonal_naive_attainment == pytest.approx(1.0) and d0.target_next3m_over_rev12 == pytest.approx(0.25)
    assert (d0.stock_units, d0.aged_180, d0.aged_365, d0.floorplan_60d) == (3, 2, 1, 1)
    assert d0.mos_proxy == pytest.approx(3.0)                  # 3 units / (12 units per 12 months)
    assert (d0.pipe_lead, d0.pipe_quote, d0.pipe_negotiation, d0.pipe_value_usd) == (0, 1, 0, 500.0)
    assert d0.conv_12m == pytest.approx(0.5)                   # one won, one lost resolved by the origin
    assert (d0.service_labor_3m, d0.service_labor_12m, d0.parts_net_3m, d0.parts_net_12m) == (1000, 1400, 50, 50)
    assert (d0.territory_id, d0.size_band, d0.brand_count, d0.month_of_origin) == ("T01", "small", 2, 12)
    assert d0.tenure_years == pytest.approx((AS_OF - pd.Timestamp("2000-01-01")).days / 365.25)


def test_future_events_and_unplanned_targets_are_invisible(t):
    f = features.build_features(t, AS_OF)
    d0 = row(f, "D0000")
    assert d0.pipe_quote == 1 and d0.pipe_value_usd == 500.0   # O1's later win and O4 are not seen
    t2 = {k: v.copy() for k, v in t.items()}
    t2["sales_target"].loc[t2["sales_target"].month == "2024-02-01", "planned_on"] = pd.Timestamp("2024-01-05")
    f2 = row(features.build_features(t2, AS_OF), "D0000")
    assert np.isnan(f2.target_next3m)                          # one window month is not planned at the origin


def test_labels_match_hand_calculation(t):
    lab = features.build_labels(t, AS_OF, data_end=pd.Timestamp("2026-10-31"))
    d0, d1 = row(lab, "D0000"), row(lab, "D0001")
    assert d0.label_revenue_next3m == 150 and d0.label_target_next3m == 300
    assert d0.label_miss_3m == 1 and d0.label_realized_shortfall_usd == 150
    assert np.isnan(d1.label_miss_3m) and np.isnan(d1.label_realized_shortfall_usd)   # Feb 2024 target missing
    assert d1.label_revenue_next3m == 0                        # a valid zero: D1 sold nothing in 2024


def test_labels_are_missing_when_the_window_is_not_complete(t):
    lab = features.build_labels(t, AS_OF, data_end=pd.Timestamp("2024-02-29"))
    assert lab.label_miss_3m.isna().all() and lab.label_revenue_next3m.isna().all()


def test_truncation_invariance_of_features_passes(t):
    r = leakage.check_truncation_invariance(features.build_features, t, ["2023-03-31", "2023-09-30", "2023-12-31"], ["dealer_id"])
    assert r.status == "pass", r.sample


def test_truncation_invariance_catches_a_leaky_builder(t):
    def leaky(tables, as_of):
        f = features.build_features(tables, as_of)
        sales = tables["retail_sale"]  # reads the whole table, ignoring as_of
        f["rev_3m"] = f.dealer_id.map(sales.groupby("dealer_id").retail_usd.sum())
        return f
    r = leakage.check_truncation_invariance(leaky, t, ["2023-12-31"], ["dealer_id"])
    assert r.status == "fail"


def test_panel_splits_follow_the_outcome_window_and_keep_labels_apart(t):
    panel = features.build_panel(t, pd.date_range("2022-12-31", "2024-03-31", freq="ME"), data_end=pd.Timestamp("2024-06-30"))
    # Not leakage.check_split_assignment: with zero violations it fails on pandas 3.1.1 (DataFrame.assign of a Series
    # onto an empty frame adopts the Series index). Reported to the integration lead; the validator is not edited here.
    expected = leakage.assign_split(panel["as_of"], 3, data_end="2024-06-30")
    assert (panel["split"].to_numpy() == expected.to_numpy()).all() and panel["split"].nunique() >= 1
    assert leakage.check_feature_label_separation(features.FEATURE_COLUMNS, [c for c in panel if c.startswith("label_")]).status == "pass"
    assert not [c for c in features.FEATURE_COLUMNS if c.startswith(leakage.LABEL_PREFIXES)]
    assert leakage.check_targets_known_at_origin(panel.dropna(subset=["label_miss_3m"]), t["sales_target"]).status == "pass"
