"""Evaluation helpers against hand-calculated values."""
import numpy as np
import pandas as pd
import pytest

from models import evaluation as ev


def test_wape_mae_bias_by_hand():
    y, p = np.array([100.0, 200.0, 0.0]), np.array([110.0, 150.0, 20.0])
    assert ev.wape(y, p) == pytest.approx((10 + 50 + 20) / 300)
    assert ev.mae(y, p) == pytest.approx(80 / 3)
    assert ev.bias(y, p) == pytest.approx((10 - 50 + 20) / 300)
    assert np.isnan(ev.wape(np.zeros(2), np.ones(2)))     # undefined, never 0


def test_classification_metrics_by_hand():
    y = np.array([1, 1, 0, 0, 1])
    s = np.array([0.9, 0.8, 0.7, 0.2, 0.1])
    m = ev.classification_metrics(y, s, threshold=0.5)
    assert m["n"] == 5 and m["prevalence"] == pytest.approx(0.6)
    assert m["precision"] == pytest.approx(2 / 3) and m["recall"] == pytest.approx(2 / 3)   # 2 of 3 flagged, 2 of 3 found
    assert m["pr_auc"] == pytest.approx((1 + 1 + 3 / 5) / 3)                                # AP: 1/1, 2/2, 3/5
    assert m["roc_auc"] == pytest.approx(4 / 6)                                              # 4 of 6 pos-neg pairs ordered
    assert m["brier"] == pytest.approx(np.mean((s - y) ** 2))


def test_single_class_metrics_are_undefined_not_zero():
    m = ev.classification_metrics(np.ones(4), np.array([0.1, 0.2, 0.3, 0.4]), threshold=0.5)
    assert np.isnan(m["roc_auc"]) and np.isnan(m["pr_auc"])


def test_precision_at_k_is_averaged_per_origin():
    df = pd.DataFrame({"as_of": ["a"] * 4 + ["b"] * 4, "y": [1, 0, 1, 0, 0, 0, 1, 1],
                       "s": [0.9, 0.8, 0.1, 0.2, 0.9, 0.8, 0.7, 0.1]})
    assert ev.precision_at_k(df, "y", "s", "as_of", k=2) == pytest.approx((0.5 + 0.0) / 2)
    assert ev.precision_at_k(df, "y", "s", "as_of", k=3) == pytest.approx((1 / 3 + 1 / 3) / 2)


def test_calibration_table_bins_and_counts():
    y = np.array([0, 0, 1, 1]); p = np.array([0.1, 0.2, 0.8, 0.9])
    t = ev.calibration_table(y, p, bins=2)
    assert list(t["n"]) == [2, 2] and list(t["observed"]) == [0.0, 1.0]
    assert t["mean_predicted"].tolist() == pytest.approx([0.15, 0.85])


def test_cluster_bootstrap_is_seeded_and_resamples_whole_dealers():
    rng = np.random.default_rng(0)
    df = pd.DataFrame({"dealer_id": np.repeat(list("abcdefghij"), 6), "y": rng.integers(0, 2, 60), "s": rng.random(60)})
    f = lambda d: ev.classification_metrics(d.y.to_numpy(), d.s.to_numpy(), 0.5)["pr_auc"]  # noqa: E731
    a = ev.cluster_bootstrap(df, f, n=50, seed=42)
    assert a == ev.cluster_bootstrap(df, f, n=50, seed=42) and a != ev.cluster_bootstrap(df, f, n=50, seed=7)
    assert a["lo"] <= a["hi"] and a["n_resamples"] == 50
    seen = []
    ev.cluster_bootstrap(df, lambda d: seen.append(len(d)) or 0.0, n=5, seed=1)
    assert all(n % 6 == 0 for n in seen)       # a resample is made of whole dealers (6 rows each)


def test_platt_calibration_is_monotone_and_fitted_on_given_scores_only():
    y = np.array([0, 0, 0, 1, 1, 1, 0, 1]); margin = np.array([-2.0, -1.5, -1.0, 1.0, 1.5, 2.0, 0.2, -0.2])
    cal = ev.fit_platt(margin, y)
    p = cal(np.array([-3.0, 0.0, 3.0]))
    assert p[0] < p[1] < p[2] and (p > 0).all() and (p < 1).all()
