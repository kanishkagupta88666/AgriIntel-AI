"""Truncation invariance and visibility rules of the schema v2 and demand feature builders (dev-scale generated data)."""
import numpy as np
import pandas as pd
import pytest

from models import data, features
from pipelines.features import demand
from pipelines.features.dealer import V2_COLUMNS, open_opportunities
from validation.leakage import check_truncation_invariance

AS_OF = ["2023-12-31", "2025-06-30"]


@pytest.fixture(scope="module")
def tables(dev_models_root):
    return data.load_tables(dev_models_root[0])[0]


def test_dealer_features_do_not_change_when_the_future_is_removed(tables):
    r = check_truncation_invariance(features.build_features, tables, AS_OF, ["dealer_id"])
    assert r.status == "pass", r


def test_demand_features_do_not_change_when_the_future_is_removed(tables):
    r = check_truncation_invariance(demand.build_demand_features, tables, AS_OF, ["territory_id", "product_family", "horizon"])
    assert r.status == "pass", r


def test_final_states_are_never_read(tables):
    """Scrambling eventual product, financing status and order status must change no feature."""
    t = dict(tables)
    t["crm_opportunity"] = t["crm_opportunity"].assign(product_id="scrambled")
    t["financing_offer"] = t["financing_offer"].assign(status="scrambled")
    t["dealer_order"] = t["dealer_order"].assign(status="scrambled")
    a = pd.Timestamp("2025-06-30")
    pd.testing.assert_frame_equal(features.build_features(tables, a), features.build_features(t, a))
    pd.testing.assert_frame_equal(demand.build_demand_features(tables, a), demand.build_demand_features(t, a))


def test_close_estimate_is_the_one_in_force_at_the_origin(tables):
    a = pd.Timestamp("2024-06-30")
    o = open_opportunities(tables, a)
    ce = tables["crm_close_estimate"]
    for oid in o.index[:25]:
        seen = ce[(ce.opportunity_id == oid) & (ce.effective_date <= a)].sort_values("effective_date")
        expected = seen.expected_close_on.iloc[-1] if len(seen) else pd.NaT
        assert o.expected_close_on[oid] == expected or (pd.isna(o.expected_close_on[oid]) and pd.isna(expected))


def test_v2_features_are_populated(tables):
    f = features.build_features(tables, "2025-06-30")
    assert f[V2_COLUMNS].notna().mean().min() > 0.5
    assert np.isfinite(f[V2_COLUMNS].fillna(0).to_numpy()).all()
