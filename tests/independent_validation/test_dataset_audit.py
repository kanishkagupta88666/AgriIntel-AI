"""validation.dataset_audit: counts must keep null, empty and zero apart, and never invent observations.

Hand-built fixtures (invented data, not project records).
"""
import numpy as np
import pandas as pd
import pytest

from validation.dataset_audit import gini, inventory, market


@pytest.fixture
def fixture_tables(tmp_path):
    t = {
        "fleet_ownership": pd.DataFrame({
            "ownership_id": ["OW1", "OW2", "OW2"],  # one duplicate key
            "unit_id": ["EU1", "EU2", "EU2"],
            "customer_id": ["C1", "", "C2"],  # one empty string
            "start_date": pd.to_datetime(["2022-01-01", "2023-01-01", "2023-01-01"]).date,
            "end_date": pd.to_datetime([None, "2024-01-01", None]).date,  # two open intervals
        }),
        "retail_sale": pd.DataFrame({"sale_id": ["RS1", "RS2"], "retail_usd": [0.0, 10.0]}),  # a valid zero
    }
    for name, df in t.items():
        df.to_parquet(tmp_path / f"{name}.parquet")
    return tmp_path, {n: pd.read_parquet(tmp_path / f"{n}.parquet") for n in t}


def test_nulls_empties_and_zeros_are_counted_separately(fixture_tables):
    path, t = fixture_tables
    inv = inventory(path, t)
    own = inv["fleet_ownership"]
    assert own["columns"]["end_date"]["nulls"] == 2
    assert own["columns"]["end_date"]["null_meaning"] == "open ownership interval (still owned)"
    assert own["columns"]["customer_id"]["empty_strings"] == 1
    assert own["columns"]["customer_id"]["nulls"] == 0
    assert own["pk_duplicates"] == 1
    sale = inv["retail_sale"]["columns"]["retail_usd"]
    assert sale["nulls"] == 0 and sale["negatives"] == 0  # 0.0 is activity data, not missing


def test_market_reports_missing_months_and_unknown_release_dates(tmp_path):
    months = pd.date_range("2022-01-01", "2022-12-01", freq="MS").delete([3, 4])  # April, May absent
    m = pd.DataFrame({"observation_id": [f"o{i}" for i in range(len(months))], "source_id": "src",
                      "series_id": "s", "geography_type": "nation", "geography_id": "US",
                      "period_start": months.strftime("%Y-%m-%d"), "period_end": months.strftime("%Y-%m-%d"),
                      "available_on": [None] * 4 + ["2022-07-15"] * (len(months) - 4),
                      "value": np.arange(len(months), dtype=float), "unit": "u", "vintage_id": None})
    f = tmp_path / "fixture_market.csv"
    m.to_csv(f, index=False)
    out = market(f, "2022-01-01", "2022-12-31")
    s = out["by_source"]["src|s"]
    assert out["rows"] == 10
    assert s["missing_months_in_history"] == 2
    assert s["missing_months_sample"] == ["2022-04", "2022-05"]
    assert out["available_on_null_total"] == 4


def test_gini_bounds():
    assert gini([5, 5, 5, 5]) == pytest.approx(0.0)
    assert gini([0, 0, 0, 10]) == pytest.approx(0.75)
