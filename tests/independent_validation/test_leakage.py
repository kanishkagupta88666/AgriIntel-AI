"""Point-in-time leakage checks: split purging, label windows, truncation invariance."""
from datetime import date

import pandas as pd
import pytest

from validation.checks import normalize
from validation.leakage import (assign_split, check_feature_label_separation, check_label_windows,
                                check_split_assignment, check_targets_known_at_origin,
                                check_truncation_invariance)


@pytest.mark.parametrize("horizon,as_of,expected", [
    # 3-month dealer risk / aftermarket windows
    (3, "2023-03-31", "train"), (3, "2024-09-30", "train"), (3, "2024-10-31", "purged"),
    (3, "2024-11-30", "purged"), (3, "2024-12-31", "validation"), (3, "2025-09-30", "validation"),
    (3, "2025-10-31", "purged"), (3, "2025-12-31", "test"), (3, "2026-07-31", "test"),
    (3, "2026-08-31", "unlabeled"), (3, "2026-09-30", "unlabeled"), (3, "2026-10-31", "inference"),
    # 6-month windows
    (6, "2024-06-30", "train"), (6, "2024-07-31", "purged"), (6, "2024-12-31", "validation"),
    (6, "2025-06-30", "validation"), (6, "2025-12-31", "test"), (6, "2026-04-30", "test"),
    (6, "2026-05-31", "unlabeled"),
    # 12-month windows: no test origin can exist with calendar-year partitions
    (12, "2023-12-31", "train"), (12, "2024-12-31", "validation"), (12, "2025-10-31", "purged"),
    (12, "2025-12-31", "unlabeled"),
])
def test_assign_split_hand_cases(horizon, as_of, expected):
    assert assign_split(pd.Series([pd.Timestamp(as_of)]), horizon).iloc[0] == expected


def test_split_assignment_check_detects_unpurged_row():
    df = pd.DataFrame({"as_of": pd.to_datetime(["2024-09-30", "2024-11-30"]), "split": ["train", "train"]})
    r = check_split_assignment(df, 3)
    assert r.status == "fail" and r.n_violations == 1


def test_label_on_incomplete_window_fails_and_null_passes():
    df = pd.DataFrame({"as_of": pd.to_datetime(["2026-07-31", "2026-08-31"]), "label": [1, 1]})
    bad = {r.check: r.status for r in check_label_windows(df, 3, "label")}
    assert bad["leakage.label_on_incomplete_window"] == "fail"
    df["label"] = [1, None]
    df["window_start"] = pd.to_datetime(["2026-08-01", "2026-09-01"])
    df["window_end"] = pd.to_datetime(["2026-10-31", "2026-11-30"])
    assert all(r.status == "pass" for r in check_label_windows(df, 3, "label"))


def test_non_month_end_origin_and_wrong_window_fail():
    df = pd.DataFrame({"as_of": pd.to_datetime(["2025-01-15"]), "label": [0],
                       "window_end": pd.to_datetime(["2025-04-30"])})
    st = {r.check: r.status for r in check_label_windows(df, 3, "label")}
    assert st["leakage.as_of_is_month_end"] == "fail" and st["leakage.window_end_convention"] == "fail"


def test_feature_label_separation():
    assert check_feature_label_separation(["rev_3m", "stock_units"], ["label_miss"]).status == "pass"
    assert check_feature_label_separation(["rev_3m", "label_miss"], ["label_miss"]).status == "fail"
    assert check_feature_label_separation(["outcome_revenue_3m"], ["label_miss"]).status == "fail"


# ---------------------------------------------------------------- truncation invariance

def clean_features(t, as_of):
    a = pd.Timestamp(as_of)
    rs, opp, ev = t["retail_sale"], t["crm_opportunity"], t["crm_stage_event"]
    recent = rs[(rs.sale_date <= a) & (rs.sale_date > a - pd.Timedelta(days=90))]
    closed = ev[(ev.event_date <= a) & ev.stage.isin(["won", "lost"])].opportunity_id
    open_opps = opp[(opp.created_on <= a) & ~opp.opportunity_id.isin(closed)]
    out = t["dealer"][["dealer_id"]].copy()
    out["sales_90d"] = out.dealer_id.map(recent.dealer_id.value_counts()).fillna(0)
    out["open_opps"] = out.dealer_id.map(open_opps.dealer_id.value_counts()).fillna(0)
    return out


def leaky_eventual_stage(t, as_of):
    """Uses each opportunity's eventual final stage, known only later."""
    out = clean_features(t, as_of)
    final = t["crm_stage_event"].sort_values("sequence").groupby("opportunity_id").stage.last()
    opp = t["crm_opportunity"]
    won = opp[opp.opportunity_id.map(final) == "won"]
    out["won_opps"] = out.dealer_id.map(won.dealer_id.value_counts()).fillna(0)
    return out


def leaky_all_sales(t, as_of):
    out = clean_features(t, as_of)
    out["sales_total"] = out.dealer_id.map(t["retail_sale"].dealer_id.value_counts()).fillna(0)
    return out


def leaky_target(t, as_of):
    """Next-3-month target without checking planned_on."""
    a = pd.Timestamp(as_of)
    tg = t["sales_target"]
    w = tg[(tg.month > a) & (tg.month <= a + pd.offsets.MonthEnd(3))]
    out = t["dealer"][["dealer_id"]].copy()
    out["target_next_3m"] = out.dealer_id.map(w.groupby("dealer_id").target_retail_units.sum()).fillna(0)
    return out


AS_OF = ["2022-01-31", "2022-02-28"]


def test_clean_feature_builder_is_truncation_invariant(tables):
    r = check_truncation_invariance(clean_features, normalize(tables), AS_OF, ["dealer_id"])
    assert r.status == "pass"


@pytest.mark.parametrize("fn,col", [(leaky_eventual_stage, "won_opps"), (leaky_all_sales, "sales_total")])
def test_leaky_feature_builders_are_detected(tables, fn, col):
    r = check_truncation_invariance(fn, normalize(tables), AS_OF, ["dealer_id"])
    assert r.status == "fail" and col in r.message


def test_unplanned_target_detected_by_truncation_and_target_check(tables):
    tg = tables["sales_target"].copy()
    tg.loc[tg.month == date(2022, 3, 1), "planned_on"] = date(2022, 1, 20)
    tables["sales_target"] = tg
    t = normalize(tables)
    r = check_truncation_invariance(leaky_target, t, ["2021-12-31"], ["dealer_id"])
    assert r.status == "fail" and "target_next_3m" in r.message
    rows = pd.DataFrame({"dealer_id": ["D1", "D2"], "as_of": pd.to_datetime(["2021-12-31"] * 2)})
    k = check_targets_known_at_origin(rows, t["sales_target"])
    assert k.status == "fail" and k.n_violations == 1
    assert check_targets_known_at_origin(rows.assign(as_of=pd.Timestamp("2022-01-31")),
                                         t["sales_target"]).status == "pass"


@pytest.mark.parametrize("index", [None, [10, 11, 12, 13]])
def test_split_check_passes_a_correct_frame(index):
    # Regression: under pandas 3 an empty selection .assign(Series) adopted the Series index and false-failed.
    as_of = pd.to_datetime(["2023-03-31", "2024-06-30", "2025-03-31", "2026-06-30"])
    df = pd.DataFrame({"as_of": as_of}, index=index)
    df["split"] = assign_split(df["as_of"], 3).to_numpy()
    r = check_split_assignment(df, 3)
    assert r.status == "pass", r.message
