"""No model feature depends on public observations or the synthetic macro series: removing them changes nothing."""
import pandas as pd

from models import data, features
from pipelines.features import customer, demand


def test_features_are_identical_without_macro_or_public_tables(dev_models_root):
    tables = data.load_tables(dev_models_root[0])[0]
    without = {k: v for k, v in tables.items() if k not in ("synthetic_macro_scenario", "market_observation")}
    for fn in (features.build_features, demand.build_demand_features, customer.replacement_rows, customer.conversion_rows):
        pd.testing.assert_frame_equal(fn(tables, "2025-06-30"), fn(without, "2025-06-30"))
